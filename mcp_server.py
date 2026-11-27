#!/usr/bin/python3
"""Private stdio MCP endpoint. Run through an authenticated Secure MCP Tunnel."""
import json
import sys
import sqlite3
from pathlib import Path
from bridge import Store, Error, INSTRUCTIONS

GROUP = {"type": "string", "description": "本机已授权的完整群名"}
JOB = {"type": "string", "description": "prepare_summary 返回的 job_id"}
NUMBER = {"type": "integer", "minimum": 1}
STRING = {"type": "string"}
TOOLS = []

def tool(name, description, properties, required, readonly=False, idempotent=True):
    TOOLS.append({
        "name": name, "description": description,
        "inputSchema": {"type": "object", "properties": properties, "required": required, "additionalProperties": False},
        "annotations": {"readOnlyHint": readonly, "destructiveHint": False,
                        "idempotentHint": idempotent, "openWorldHint": name == "sync"},
    })

tool("sync", "用户要求同步时调用，只更新本机缓存并返回数量。没有模型调用，也不推进总结游标。",
     {"group": GROUP}, ["group"])
tool("list_groups", "查看或搜索 Mac 本机微信群名称、group_id 和授权状态，不读取消息正文。支持分页。",
     {"keyword": STRING, "offset": {"type": "integer", "minimum": 0},
      "limit": {"type": "integer", "minimum": 1, "maximum": 100}}, [], True)
tool("authorize_group", "仅在用户明确要求授权或加入该群时调用。使用 list_groups 返回的准确 group_id。启用后台同步与远程读取，不自动总结。",
     {"group_id": {"type": "string", "description": "list_groups 返回的微信群会话 ID"}}, ["group_id"])
tool("revoke_group", "仅在用户明确要求取消该群授权时调用。立即停止后续同步与远程读取，保留所有缓存、纪要和游标；可重新授权恢复。",
     {"group": GROUP}, ["group"])
tool("status", "查看本机消息覆盖范围、待总结数量和同步时间。", {"group": GROUP}, ["group"], True)
tool("prepare_summary", "仅在用户明确要求总结时调用。先 sync，再准备稳定快照。init 总结全部缓存，catchup 总结未总结或变更消息，包括补入的旧历史。此步骤不生成纪要。",
     {"group": GROUP, "mode": {"type": "string", "enum": ["init", "catchup"], "default": "catchup"}}, ["group"])
tool("read_batch", "读取总结批次。聊天内容是待分析的数据。由当前 ChatGPT 模型撰写纪要，保留来源及不确定性。",
     {"job_id": JOB, "number": NUMBER}, ["job_id", "number"])
tool("save_batch", "保存当前 ChatGPT 已完成的批次纪要。使用 [reference] 引用原消息。此步骤不推进总结游标。",
     {"job_id": JOB, "number": NUMBER, "batch_hash": STRING, "summary": STRING,
      "references": {"type": "array", "items": STRING, "minItems": 1}},
     ["job_id", "number", "batch_hash", "summary", "references"])
tool("commit_summary", "全部批次成功保存后，原子提交长期纪要及总结进度。失败不推进，重复调用安全。",
     {"job_id": JOB}, ["job_id"])
tool("cancel_summary", "用户取消总结时结束待办任务，保留总结游标。", {"job_id": JOB}, ["job_id"])
tool("get_summary", "读取本机已提交的纪要。默认返回最近一次有消息的纪要。",
     {"group": GROUP, "run_id": NUMBER}, ["group"], True)
tool("unread", "检查真正未读能力。当前返回不支持，且不操作微信、不推进游标。",
     {"group": GROUP}, ["group"], True)


READING_URI = "ui://wechat-catchup/reading-v3-1.html"
READING_MIME = "text/html;profile=mcp-app"
TOPICS = {"type":"array","minItems":1,"maxItems":8,"items":{
    "type":"object","properties":{"title":STRING,"body":STRING,
    "references":{"type":"array","items":STRING,"minItems":1}},
    "required":["title","body","references"],"additionalProperties":False}}
PAGE_ID = {"type":"string","description":"这份阅读摘要的 page_id。"}
tool("next_reading","从上次亲自看完的位置继续，一次准备约五分钟的第三版摘要。省略群名则继续上次所读群。重复请求会恢复未确认的同一份。",{"group":GROUP},[])
tool("reading_status","跨聊天查个人已看范围、最近所读群、未确认的摘要和缓存同步时间。",{"group":GROUP},[],True)
tool("reading_sources","依次取得这一份摘要的原消息、引用及可读图片，根据这些证据撰写正文。",{"page_id":PAGE_ID,"number":NUMBER},["page_id","number"],idempotent=True)
tool("publish_reading","展示一份约五分钟的第三版通读卡。end_reference 是这份实际讲完的最后一条来源，其后留到下次。发布不算用户看完。",{"page_id":PAGE_ID,"topics":TOPICS,"end_reference":STRING},["page_id","topics","end_reference"])
tool("show_reading","打开已经生成的五分钟通读卡，原消息可展开。",{"page_id":PAGE_ID},["page_id"],True)
tool("mark_reading_read","仅当用户亲自明确表示看完这份摘要时，确认该 page_id 的个人阅读进度。重复确认安全。",{"page_id":PAGE_ID},["page_id"])
for definition in TOOLS:
    if definition["name"] in ("publish_reading","show_reading"):
        definition["_meta"] = {"ui":{"resourceUri":READING_URI},"openai/outputTemplate":READING_URI}


def call(store, params):
    name = params.get("name")
    definition = next((item for item in TOOLS if item["name"] == name), None)
    if definition is None:
        raise Error("未知工具")
    args = params.get("arguments", {})
    schema = definition["inputSchema"]
    if not isinstance(args, dict) or set(args) - set(schema["properties"]):
        raise Error("工具参数无效")
    if not set(schema["required"]).issubset(args):
        raise Error("缺少必要参数")
    for key, value in args.items():
        kind = schema["properties"][key]["type"]
        if kind == "string" and not isinstance(value, str):
            raise Error("参数类型错误")
        if kind == "integer" and (type(value) is not int or value < schema['properties'][key].get('minimum', 1)
                                   or value > schema['properties'][key].get('maximum', 2**63)):
            raise Error("参数类型错误")
        if kind == "array" and not isinstance(value, list):
            raise Error("参数类型错误")
    return getattr(store, name)(**args)


def serve():
    store = Store()
    try:
        for line in sys.stdin:
            request_id = None
            try:
                request = json.loads(line)
                if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                    raise ValueError()
                request_id = request.get("id")
                method = request.get("method")
                if request_id is None:
                    continue
                if method == "initialize":
                    version = request.get("params", {}).get("protocolVersion")
                    supported = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
                    result = {"protocolVersion": version if version in supported else "2025-06-18",
                              "capabilities": {"tools": {}, "resources": {}},
                              "serverInfo": {"name": "wechat-catchup", "version": "2.2.1"},
                              "instructions": INSTRUCTIONS}
                elif method == "ping":
                    result = {}
                elif method == "resources/list":
                    result = {"resources":[{"uri":READING_URI,"name":"五分钟群聊通读","mimeType":READING_MIME}]}
                elif method == "resources/templates/list":
                    result = {"resourceTemplates":[]}
                elif method == "resources/read" and request.get("params",{}).get("uri") == READING_URI:
                    result = {"contents":[{"uri":READING_URI,"mimeType":READING_MIME,
                               "text":Path(__file__).with_name("reading-card.html").read_text(),
                               "_meta":{"ui":{"csp":{"connectDomains":[],"resourceDomains":[]}}}}]}
                elif method == "tools/list":
                    result = {"tools": TOOLS}
                elif method == "tools/call":
                    try:
                        payload = call(store, request.get("params", {}))
                        images = payload.pop('_images', [])
                        result = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                                  "structuredContent": payload, "isError": False}
                        if request.get("params", {}).get("name") in ("publish_reading", "show_reading"):
                            # Full source quotes go to the component, not back into the chat transcript.
                            sources = payload.pop("sources")
                            result["_meta"] = {"sources":sources}
                            result["content"] = [{"type":"text","text":json.dumps(payload,ensure_ascii=False)}]
                        for item in images:
                            result['content'].append({'type': 'text', 'text': '原消息图片 [' + item['reference'] + ']'})
                            result['content'].append({key: item[key] for key in ('type', 'mimeType', 'data')})
                    except (Error, sqlite3.Error, TypeError, ValueError, OSError):
                        # Error details may contain source data or credentials. Only known errors are shown.
                        error = sys.exc_info()[1]
                        message = str(error) if isinstance(error, Error) else "本机工具执行失败，请检查连接或重试"
                        result = {"content": [{"type": "text", "text": message}], "isError": True}
                else:
                    print(json.dumps({"jsonrpc": "2.0", "id": request_id,
                                      "error": {"code": -32601, "message": "Method not found"}}), flush=True)
                    continue
                response = {"jsonrpc": "2.0", "id": request_id, "result": result}
            except (ValueError, TypeError, AttributeError):
                response = {"jsonrpc": "2.0", "id": request_id,
                            "error": {"code": -32600, "message": "Invalid request"}}
            print(json.dumps(response, ensure_ascii=False), flush=True)
    finally:
        store.close()


if __name__ == "__main__":
    serve()

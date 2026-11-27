"""Run as a local stdio MCP server, or test it using the official MCP client."""
import argparse
import asyncio
import json
import sys
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP
import studio as s


def serve(target):
    s.initialize()
    server = FastMCP("不露脸 IP 创作台 · 地球带货日记", instructions="工具作者为地球带货日记，仅限非商业使用，请保留署名。从角色和模板创建口播分镜。领取分配给这个客户端的任务，按原始台词和时序交回。")

    def record_call():
        if target != "selftest":
            with s.database() as db:
                s.put(db, "receipt", {"id": target, "at": time.time()})

    @server.tool()
    def list_templates() -> list:
        """List the local animation templates and their template ids."""
        record_call()
        return s.TEMPLATES

    @server.tool()
    def list_characters() -> list:
        """List the saved presenters and their ids."""
        record_call()
        with s.database() as db:
            return [{"id":ip["id"],"name":ip["name"],"persona":ip["bio"]} for ip in s.rows(db,"ip")]

    @server.tool()
    def create_text_draft(title:str, script:str, character_id:str, template_id:str="paper", aspect:str="9:16") -> dict:
        """Create an editable, locally estimated storyboard using the provided script."""
        record_call()
        draft = s.create_draft({"title":title,"text":script,"ip":character_id,"template":template_id,"aspect":aspect})
        return {"id":draft["id"],"title":draft["title"],"shotCount":len(draft["shots"]),"revision":draft["rev"]}

    @server.tool()
    def list_assignments() -> list:
        """List open storyboard and character tasks assigned to this client."""
        record_call()
        with s.database() as db:
            return [s.public_job(j) for j in s.rows(db,"job") if j["target"]==target
                    and (j["status"] in ("待领取","已领取") or (j["status"]=="待核对" and j.get("stopReason")=="client_idle"))
                    and j.get("claimedVia")!="cli"
                    and s.read(db,j["kind"],j["key"])["rev"]==j["rev"]]

    @server.tool()
    def claim_assignment(task_id:str, model_used:str="") -> dict:
        """Claim or resume this client's assignment. Report a requested model to enable automatic pickup of image files."""
        record_call()
        job, _ = s.claim_job(task_id, target, "mcp", model_used)
        return s.brief(job)

    @server.tool()
    def get_assignment(task_id:str) -> dict:
        """Claim and read an assignment, including the script or the required images and exact delivery directory."""
        return claim_assignment(task_id)

    @server.tool()
    def deliver_outline(task_id:str, theme:str, scenes:list[dict], model_used:str="", art:dict|None=None) -> dict:
        """Submit the whole-film theme, contiguous scene ranges with purpose/visual, and art (motif, light, host, frames) from artGuide. Claim again for directions."""
        record_call()
        return s.deliver_outline(task_id,target,{"theme":theme,"scenes":scenes,"art":art},model_used)

    @server.tool()
    def deliver_storyboard(task_id:str, shots:list[dict], model_used:str="") -> dict:
        """Return this assignment's requested batch with global index, action, side, motion and executable direction. Claim again for the next batch."""
        record_call()
        return s.deliver_shots(task_id,target,shots,model_used)

    @server.tool()
    def deliver_character(task_id:str, files:dict[str,str], model_used:str="") -> dict:
        """Deliver the requested image filenames from the assignment directory, keyed by front, threequarter, side or back."""
        record_call()
        return s.deliver_character(task_id,target,files,model_used)

    server.run(transport="stdio")


async def probe():
    params = StdioServerParameters(command=sys.executable,args=["-X","utf8",str(s.APP/"agent_bridge.py"),"--client","selftest"])
    # Forward the selected data directory too when running an isolated preview.
    import os
    params.env = {"IP_STUDIO_DATA":str(s.DATA), "PYTHONUTF8":"1", "SYSTEMROOT":os.environ.get("SYSTEMROOT","C:\\Windows")}
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            init = await session.initialize()
            tools = await session.list_tools()
            result = await session.call_tool("list_templates", {})
            if result.isError or not result.content:
                raise RuntimeError("模板工具未返回数据。")
            return {"protocol":init.protocolVersion,"tools":[t.name for t in tools.tools],"at":time.time()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--client", choices=["codex","claude","cursor","gemini","copilot","google","workbuddy","other","selftest"], default="other")
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(asyncio.run(probe()),ensure_ascii=False))
    else:
        serve(args.client)

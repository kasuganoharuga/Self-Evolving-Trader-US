"""Import local IBKR connector files with a running US Desk, no token on disk."""
import json
from pathlib import Path
import sys
import httpx

HOST="http://127.0.0.1:8778"
INBOX=Path(__file__).resolve().parent/"local"/"inbox"


def main():
    INBOX.mkdir(parents=True, exist_ok=True)
    files=list(INBOX.glob("*.json"))
    if not files:
        print("没有待导入的 IBKR 文件。")
        return 0
    failed=0
    with httpx.Client(base_url=HOST,timeout=15,trust_env=False,follow_redirects=False) as client:
        result=client.get("/api/state").json()
        if result["version"]!="US 1.2":
            raise SystemExit("请先启动当前版本的美股工作台。")
        for file in files:
            try:
                obj=json.loads(file.read_text(encoding="utf-8-sig"))
                r=client.post("/api/ibkr/import",json=obj,headers={"Origin":HOST,"X-Desk-Key":result["key"]})
                if not r.is_success:
                    print(file.name,r.json()["error"])
                    failed+=1
                    continue
                print(r.json()["symbol"],"已更新")
                file.replace(file.with_suffix(".imported"))
            except (ValueError, OSError, httpx.HTTPError):
                print(file.name,"导入失败，请检查文件和本机服务。")
                failed+=1
    return 1 if failed else 0


if __name__=="__main__":
    sys.exit(main())

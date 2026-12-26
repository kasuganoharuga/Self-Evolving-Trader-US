"""Headless end-to-end UI check with an isolated ledger and no outgoing requests.
Run from project root via python -m usdesk.tests.ui_check (Chrome + playwright).
"""
import tempfile
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright, expect
from usdesk import server, ibkr, paper
from usdesk.autopilot import Engine
from usdesk.tests.fixtures import candles


def main():
    errors=[]
    with tempfile.TemporaryDirectory() as temp, patch.object(paper,"FILE",Path(temp)/"paper.ledger"), \
            patch.object(server.m,"LOCAL",candles(temp,server.DEFAULT)), \
            patch.object(server,"LOCAL",Path(temp)), \
            patch.object(ibkr.login,"path",Path(temp)/"disabled"), \
            patch.object(server,"engine",Engine(Path(temp)/"autotest.json")), \
            patch.object(Engine,"practice",return_value=None), \
            patch.object(server.robot.research,"key",return_value=None), \
            patch.object(server.tickets,"FOLDER",Path(temp)/"review"), \
            patch.object(server.schedules,"DB",Path(temp)/"schedule.db"), \
            patch.object(server.live_limits,"DB",Path(temp)/"limits.db"), \
            patch.object(paper,"last_due",return_value=0), patch.object(server.m,"last_due",return_value=0), \
            patch.object(server,"watched",return_value=server.DEFAULT), \
            TestClient(server.app,base_url=ibkr.ORIGIN) as client, sync_playwright() as pw:
        def dispatch(route):
            req=route.request
            url=urlsplit(req.url)
            if req.url.startswith(ibkr.ORIGIN+"/") and not url.path.startswith(("/api/analysis","/api/ibkr/","/api/refresh")):
                response=client.request(req.method,url.path+("?"+url.query if url.query else ""),content=req.post_data_buffer,
                    headers={k:v for k,v in req.headers.items() if k in ("origin","content-type","x-desk-key")})
                return route.fulfill(status=response.status_code,headers=dict(response.headers),body=response.content)
            errors.append("Unauthorised request in UI test")
            route.abort()
        browser=pw.chromium.launch(channel="chrome",headless=True)
        page=browser.new_page(viewport={"width":1440,"height":930})
        page.set_default_timeout(5000)
        page.route("**/*",dispatch)
        page.on("pageerror",lambda exc:errors.append(str(exc)))
        page.on("dialog",lambda dialog:dialog.accept())
        page.goto(ibkr.ORIGIN+"/")
        expect(page.locator("#ticker")).to_have_text("AAPL")
        page.click("#draft")
        page.click("#atr")
        page.click("#place")
        expect(page.locator("#ledger")).to_contain_text("AAPL")
        assert len(paper.book()["orders"])==1
        page.click("[data-cancel]")
        expect(page.locator("#ledger")).to_contain_text("暂无模拟挂单")
        assert not paper.book()["orders"]
        page.click('[data-s="MSFT"]')
        expect(page.locator("#ticker")).to_have_text("MSFT")
        for tf in ["1h","4h","30m","1w","1d"]:
            page.click(f'[data-tf="{tf}"]')
            page.locator(f'[data-tf="{tf}"].active').wait_for()
        page.click('[data-tab="play"]')
        page.click("#play button")
        expect(page.locator("#result")).to_contain_text("单笔盈亏")
        assert not paper.book()["trades"]
        page.click("#broker")
        expect(page.locator("#modal")).to_contain_text("保留 OpenAI 连接")
        expect(page.locator("#port")).to_have_value("7497")
        expect(page.locator("#authorize")).to_have_count(0)
        page.click("#dismiss")
        page.click("#orderTicket")
        expect(page.locator("#env")).to_have_value("PAPER")
        page.fill("#orderQty","2")
        page.fill("#orderPrice","1")
        page.select_option("#env","LIVE")
        expect(page.locator("#riskLive")).to_be_visible()
        expect(page.locator('button[value="review"]')).to_be_hidden()
        expect(page.locator('button[value="review"]')).to_be_disabled()
        expect(page.locator("#orderPrice")).to_have_value("")
        page.select_option("#env","PAPER")
        page.select_option("#action","BUY")
        page.fill("#orderQty","1")
        page.fill("#orderPrice","1")
        page.check("#agree")
        page.click('button[value="review"]')
        expect(page.locator("#modalTitle")).to_contain_text("尚未提交")
        assert len(list(server.tickets.FOLDER.glob("*.json")))==1
        assert not list(server.tickets.FOLDER.glob("*.used"))
        assert not paper.book()["orders"]
        page.click("#dismiss")
        page.click("#schedule")
        expect(page.locator("#planMode")).to_have_value("DRY")
        page.select_option("#planDay",index=1)
        original=page.inner_text("#windowPreview")
        page.click('[data-zone="ny"]')
        assert page.inner_text("#windowPreview")==original
        page.select_option("#planSide","BUY")
        page.fill("#planQty","2")
        page.fill("#planPrice","1.13")
        page.click("#planPrepare")
        expect(page.locator("#modalTitle")).to_contain_text("演练通过")
        assert not server.schedules.DB.exists()
        page.click("#newPlan")
        page.select_option("#planDay",index=1)
        page.fill("#planPrice","13")
        page.select_option("#planMode","LIVE")
        expect(page.locator("#planPrice")).to_have_value("")
        expect(page.locator("#planWarning")).to_contain_text("实盘上限")
        page.select_option("#planSide","SELL")
        page.fill("#planQty","1")
        page.fill("#planPrice","1.25")
        page.check("#planAgree")
        page.fill("#planQty","3")
        expect(page.locator("#planAgree")).not_to_be_checked()
        page.check("#planAgree")
        page.click("#planPrepare")
        expect(page.locator("#scheduleRef")).to_be_visible()
        assert server.schedules.recent()[0]["state"]=="Draft"
        page.click("#planList")
        page.click("[data-discard]")
        expect(page.locator("#modalContent")).to_contain_text("已作废")
        assert server.schedules.recent()[0]["state"]=="Discarded"
        assert not paper.book()["orders"]
        page.click("#dismiss")
        page.click('#sections [href="#ai-sim"]')
        expect(page.locator("#autoPage")).to_contain_text("定时已关闭")
        expect(page.locator("#oneScan")).to_be_disabled()
        expect(page.locator("#practice")).to_be_visible()
        expect(page.locator("#doReview")).to_be_disabled()
        expect(page.locator("#orderTicket")).to_be_hidden()
        # The journal only reads saved observations. Keep the source in a temporary book.
        stamp=1767047400
        sample=dict(symbol="TEST",known=stamp,asof=stamp-3600,cycle="上涨通道",interval="30m",
                    source="历史练习",outcome="tp",short=[60,1.1],labels={},result=2.0)
        saved=server.engine.data()
        saved["cards"]=[dict(sample,known=stamp+i) for i in range(13)]
        saved["history"]=[dict(at=stamp,manual=True,asof=stamp-1800,symbols=["TEST","XYZ","ABC"],summary="模拟测试",
                               model="claude-sonnet-5-6",picks=[dict(symbol="TEST",action="WATCH",
                               reason="<b>条件不足</b>",result="继续观察"),dict(symbol="XYZ",action="BUY",
                               reason="示例",result="已达上限")])]
        page.click('#sections [href="#ai-learning"]')
        expect(page.locator("#journalRows")).to_contain_text("条件不足")
        expect(page.locator("#journalRows .jPick p b")).to_have_count(0)
        page.select_option("#jMode","BUY")
        expect(page.locator("#journalRows .jTitle")).to_contain_text("XYZ 买入信号")
        page.select_option("#jMode","all")
        page.fill("#jSymbol","abc")
        expect(page.locator("#journalRows .jTitle")).to_contain_text("仅参与比较")
        page.click("#jClear")
        expect(page.locator("#journalRows .jTitle")).to_contain_text("TEST 观察")
        page.click('#jNav [data-area="cards"]')
        expect(page.locator("#journalRows details")).to_have_count(12)
        page.click("#jNext")
        expect(page.locator("#jPage")).to_have_text("2 / 2")
        expect(page.locator("#journalRows details")).to_have_count(1)
        page.fill("#jSymbol","aapl")
        expect(page.locator("#journalRows")).to_contain_text("没有符合条件")
        page.click("#jClear")
        expect(page.locator("#journalRows details")).to_have_count(12)
        page.click('#jNav [data-area="live"]')
        expect(page.locator("#journalRows")).to_contain_text("暂无本机实盘回报")
        page.click('#sections [href="#performance"]')
        expect(page.locator("#pEmpty")).to_contain_text("尚无已结算")
        expect(page.locator("#pMetrics strong").first).to_have_text("—")
        page.click('#pSwitch [data-book="live"]')
        expect(page.locator("#pInfo")).to_contain_text("AI 实盘")
        page.select_option("#pPeriod","month")
        expect(page.locator("#pNote")).to_contain_text("TWS")
        page.click('#pSwitch [data-book="sim"]')
        expect(page.locator("#pInfo")).to_contain_text("AI 模拟")
        page.click('#sections [href="#settings"]')
        for language,label in [("ja","運用成績"),("en","Performance"),("zh-TW","收益統計"),("zh-CN","收益统计")]:
            page.select_option("#uiLanguage",language)
            expect(page.locator('#sections [href="#performance"]')).to_have_text(label)
            expect(page.locator("#liveCap")).to_have_value("1000")
        expect(page.locator("#startupToggle")).to_be_disabled()
        expect(page.locator("#liveStatus")).to_have_text("已锁定")
        expect(page.locator("#liveCap")).to_have_value("1000")
        expect(page.locator('select[name="scanModel"]')).to_have_value("claude-haiku-5-5")
        expect(page.locator('select[name="reviewModel"]')).to_have_value("claude-opus-5-6")
        expect(page.locator('select[name="model"]')).to_have_value("claude-sonnet-5-6")
        page.fill('input[name="stopPct"]',"1.5")
        page.fill('input[name="targetPct"]',"6")
        page.fill('input[name="sessions"]',"3")
        page.select_option('select[name="overnight"]',"protect")
        page.select_option('select[name="manual"]',"attach")
        page.fill("#liveCap","700")
        with page.expect_response("**/api/live/budget"):
            page.click("#saveLive")
        assert server.live_limits.info()["cap"]==700
        assert server.live_limits.info()["protection"]==dict(stopPct=1.5,targetPct=6,sessions=3,overnight="protect",manual="attach")
        assert server.engine.state()["settings"]["cap"]==5000
        page.fill('#simConfig input[name="cap"]',"4300")
        page.select_option('#simConfig select[name="model"]',"claude-haiku-5-5")
        page.select_option('select[name="scanModel"]',"claude-sonnet-5-6")
        page.select_option('select[name="reviewModel"]',"claude-sonnet-4-6")
        page.fill('input[name="cardsPerSide"]',"4")
        with page.expect_response("**/api/ai-sim/settings"):
            page.click("#saveSim")
        assert server.engine.state()["settings"]["cap"]==4300
        assert server.engine.state()["settings"]["model"]=="claude-haiku-5-5"
        assert server.engine.state()["settings"]["scanModel"]=="claude-sonnet-5-6"
        assert server.engine.state()["settings"]["reviewModel"]=="claude-sonnet-4-6"
        assert server.engine.state()["settings"]["cardsPerSide"]==4
        assert server.live_limits.info()["cap"]==700
        assert not server.live_limits.info()["active"] and not server.engine.state()["enabled"]
        page.click('#sections [href="#desk"]')
        page.set_viewport_size(dict(width=390,height=850))
        page.wait_for_timeout(300)
        assert page.locator("body").evaluate("(e)=>e.scrollWidth")<=390
        page.click('[data-s="SPY"]')
        expect(page.locator("#ticker")).to_have_text("SPY")
        page.click("#schedule")
        expect(page.locator("#planForm")).to_be_visible()
        assert page.locator("#modal").evaluate("(e)=>e.scrollWidth<=e.clientWidth")
        page.click("#dismiss")
        for section in ["settings","ai-sim","ai-learning","performance"]:
            page.click(f'#sections [href="#{section}"]')
            page.wait_for_timeout(300)
            assert page.locator("body").evaluate("(e)=>e.scrollWidth")<=390
        assert not errors,errors
        browser.close()
        print("UI passed: desk, replay, orders, simulation, journal filtering/paging, settings and mobile.")


if __name__=="__main__":
    main()

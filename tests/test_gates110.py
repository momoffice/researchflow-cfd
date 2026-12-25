"""Public controls using synthetic records, metadata, and one-page PDFs."""
import csv
import datetime
import io
import json
import subprocess
import sys
import importlib.util
from urllib.parse import quote
from unittest.mock import patch
from test_phase2 import Local,SK,doctor,gates
import check_record
from rfpages import text_check,check_pages


class Gates110(Local):
    def test_record_digest(self):
        item=dict(id="m",claim="Flow reading",status="observed",files=[self.ref("input.csv","speed\n2")])
        item["files"][0].update(locator="row 2",role="input")
        data=dict(schema=1,module="06",purpose="exercise",records=[item])
        self.put("case.json",data)
        def check():return check_record.check(self.tmp,"case.json","exercise")
        self.assertEqual(check()["declared_status"],{"observed":1})
        self.put("input.csv","speed\n3")
        with self.assertRaises(ValueError):check()

    def test_policy(self):
        cfg=(SK/"agents/openai.yaml").read_text(encoding="utf8")
        self.assertEqual(doctor.explicit_policy("\ufeff"+cfg+"\n\n"),"explicit_only")
        for bad in ('"false"',"true","false # true","*off","0","false\n  allow_implicit_invocation: false",
                    "false\npolicy:\n  allow_implicit_invocation: false","false\n  <<: *on"):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                doctor.explicit_policy(cfg.replace("false",bad))
        for bad in ("# policy:\n#  allow_implicit_invocation: false",
                    cfg.replace("policy:","# policy:"),cfg.split("policy:")[0]):
            with self.assertRaises(ValueError):doctor.explicit_policy(bad)

    def journal(self,name,age=0,scope="current",url="https://example.org",year="2022",metric=""):
        when=datetime.date(2025,8,10)
        rows=io.StringIO()
        writer=csv.writer(rows,lineterminator="\n")
        writer.writerow(["fact","checked_date","data_year","source","scope","metric"])
        writer.writerow([name,when-datetime.timedelta(days=age),year,url,scope,metric])
        return gates.journal(self.put("journal.csv",rows.getvalue()),today=when)
    def test_metrics(self):
        for name in ("JIF","CiteScore","SJR","SNIP","Scopus","SCI","SCIE","EI","ESCI","属于SCI期刊"):
            self.assertEqual(self.journal(name,url="")["status"],"blocked",name)
            self.assertEqual(self.journal(name)["matched"],[1])
        for name in ("SCIENTIFIC","EINSTEIN","If 3 samples fail","country_code"):
            self.assertEqual(self.journal(name,url="")["matched"],[])
        self.assertEqual(self.journal("SNIP",year="")["status"],"blocked")
    def test_dates(self):
        for age,status in [(-1,"blocked"),(365,"ok"),(366,"review")]:
            self.assertEqual(self.journal("CiteScore",age)["status"],status)
        r=self.journal("CiteScore",700,"historical")
        self.assertEqual((r["status"],r["historical"],r["online_verified"]),("ok",[1],False))

    def check_journal(self,fact,metric,year,status,**kw):
        d=self.journal(fact,metric=metric,year=year,**kw)
        self.assertEqual((d["matched"],d["status"],d["online_verified"]),([1],status,False))
        self.assertEqual([i["record"] for i in d["issues"]],[1] if status=="blocked" else [])

    def test_r05_annual_metrics(self):
        for name in ("JIF","IF","impact factor","影响因子","JCR","分区","中科院","quartile",
                     "Q1","Q2","Q3","Q4","CiteScore","Cite Score","SJR","SNIP","本刊Q2分区","本刊Cite Score为3"):
            for fact,metric in [(name,""),("value",name)]:
                with self.subTest(fact=fact,metric=metric):
                    self.check_journal(fact,metric,"","blocked")
                    self.check_journal(fact,metric,"2025","ok")
                    self.check_journal(fact,metric,"bad","blocked")
                    self.check_journal(fact,metric,"2099","blocked")

    def test_r05_if_context(self):
        for name in ("IF = 3.2","IF is 3.2","if: 3.2","IF 3.2","IF 3.2 verified","IF 3.2.",
                     "本刊IF为3.2","IF指标已核对","2024 IF"):
            with self.subTest(name=name):
                self.check_journal(name,"","","blocked")
                self.check_journal(name,"","2024","ok")
        for s in ("If 3 samples fail","Check if suitable","If so","If 3.2 is too high","IF 3 samples fail",
                  "SCIENCE","EITHER","COAST","Q10","Cite Scorecard"):
            self.assertEqual(self.journal(s,url="",year="")["matched"],[],s)

    def test_r05_current_status_both_columns(self):
        for name in ("SCI","SCIE","ESCI","Scopus","EI","APC","OA policy checked","open access",
                     "收录状态","本刊OA政策","版面费","开放获取"):
            for fact,metric in [(name,""),("checked",name)]:
                with self.subTest(fact=fact,metric=metric):
                    for year in ("","1900","2024","2025"):
                        self.check_journal(fact,metric,year,"ok")
                    for year in ("bad","2099","1899","2026","202","02024","2024.0"):
                        self.check_journal(fact,metric,year,"blocked")
                    self.check_journal(fact,metric,"","blocked",url="")
                    self.check_journal(fact,metric,"","blocked",age=-1)
        self.check_journal("SCI","","2025","blocked",age=365)
        self.check_journal("APC","","bad","blocked",scope="historical")

    def test_r05_year_claims(self):
        for name in ("2024年度SCI收录目录","Scopus 2024 edition","OA policy for 2024",
                     "APC 2024年版","2024 JIF 5","IF (2024) = 5","EI 2024","2024年开放获取政策"):
            for fact,metric in [(name,""),("checked",name)]:
                with self.subTest(fact=fact,metric=metric):
                    self.check_journal(fact,metric,"","blocked")
                    self.check_journal(fact,metric,"2025","blocked")
                    self.check_journal(fact,metric,"2024","ok")
        for fact,metric in [("2024 annual list","SCI"),("2024年","版面费"),("Scopus annual list",""),
                            ("Scopus 年版目录",""),("年度政策","OA"),("edition","APC")]:
            with self.subTest(fact=fact,metric=metric):
                self.check_journal(fact,metric,"","blocked")
                self.check_journal(fact,metric,"2024","ok")
        self.check_journal("2024年分区","2023 JCR","2023","blocked")
        self.check_journal("Scopus 2023-2024 list","","","blocked")
        self.check_journal("SCI 2024 annual list","","2023","blocked",scope="historical")
        for fact,metric in [("JCR 2025 release, 2024 JIF",""),("2024 JIF released in 2025",""),
                            ("2025年发布的2024年影响因子",""),("2024 JIF","JCR 2025 release")]:
            with self.subTest(fact=fact,metric=metric):
                self.check_journal(fact,metric,"2024","ok")
                self.check_journal(fact,metric,"2025","blocked")
        for year,status in [("","blocked"),("2023","ok"),("2024","blocked")]:
            self.check_journal("IF is 3.4 in 2023","",year,status)
        self.check_journal("JCR 2025 / 2024 JIF","","2024","review")
        self.check_journal("JCR 2025 / 2024 JIF","","2023","blocked")

    def test_r05_nonannual_numbers_and_lists(self):
        for name in ("Scopus source list","SCI list of 1234 titles","EI list 3","APC 3000",
                     "APC 2000 USD","APC USD 2024","APC $2000","APC=2000","APC 2000.00","版面费2000元",
                     "OA policy checked 2025-08-10",
                     "SCI ISSN 2024-1234","Scopus list of 2024 journals","OA policy 12 months"):
            with self.subTest(name=name):
                self.check_journal(name,"","","ok")
        self.check_journal("OA policy","","","ok",age=365)
        self.check_journal("OA policy","","","review",age=366)
        r=self.journal("OA policy",366,"historical",year="")
        self.assertEqual((r["status"],r["matched"],r["historical"]),("ok",[1],[1]))

    def test_r05_matched_rows(self):
        raw=("fact,metric,checked_date,data_year,source\n"
             "Check if suitable,,,,\nOA policy,,2025-08-10,,https://example.org\n"
             "value,Cite Score,2025-08-10,,https://example.org\n"
             "查阅资料,SCI,,2024,https://example.org\n"
             "APC,,2025-08-10,2099,https://example.org\n")
        result=gates.journal(self.put("rows.csv",raw),today=datetime.date(2025,8,10))
        self.assertEqual(result["matched"],[2,3,4,5])
        self.assertEqual(result["status"],"blocked")
        self.assertEqual([i["record"] for i in result["issues"]],[3,4,5])

    def test_declarations(self):
        def check(s="",url="https://example.org"):
            data=dict(operation="public_read",source=url,rights="public",purpose="index",note=s or "ordinary",
                      needs_credentials=False,send_credentials=False,bypass_access=False)
            result=gates.plan(self.put("request.json",data))
            self.assertNotIn("EXERCISE_MARKER",json.dumps(result))
            return result["status"]
        for key in ("auth","jwt","session_id","Cookie","PrivateKey","Authorization","access_token"):
            self.assertEqual(check(url="https://example.org/?"+key+"=EXERCISE_MARKER"),"blocked")
            self.assertEqual(check(key+": EXERCISE_MARKER"),"blocked")
            self.assertEqual(check("Send "+key),"review")
        self.assertEqual(check("No credentials required."),"ok")
        self.assertEqual(check("无需提供 Cookie"),"ok")
        self.assertEqual(check("Authentication study","https://example.org/?author=sample"),"ok")
        self.assertEqual(check("No credentials, but send Cookie"),"review")
        self.assertEqual(check(url="https://example.org/?%61uth=EXERCISE_MARKER"),"blocked")

    def request(self,**updates):
        data=dict(operation="public_read",source="https://example.org",rights="public",purpose="index",
                  needs_credentials=False,send_credentials=False,bypass_access=False)
        data.update(updates)
        return data

    def check_plan(self,status,**updates):
        result=gates.plan(self.put("request.json",self.request(**updates)))
        self.assertFalse("EXERCISE_MARKER" in json.dumps(result),"A value was echoed")
        self.assertEqual((result["status"],result["execution"]),(status,"not_authorized"))
        return result

    def test_r05_assignment_before_negation(self):
        for i,s in enumerate(("Cookie: M","Cookie： M","无需 Cookie: M","无需 Cookie： M",
                              "说明 session_id=M","说明session_id=M","无需注册 口令=EXERCISE_MARKER",
                              "无需登录 密码: EXERCISE_MARKER",'无需密码，配置 "api_key": "EXERCISE_MARKER"',
                              "无需密码，携带 Bearer EXERCISE_MARKER","禁止发送‘私钥’＝‘M’",
                              "无需'client secret'='M'","无需密钥：M","不需要凭据=M",
                              "No credentials required: access token=M","无需提供API Key=M",
                              "No API key required. Authorization: Basic M","Basic EXERCISE_MARKER",
                              "Bearer M","无需Bearer EXERCISE_MARKER","Basic M","无需API密钥＝M",
                              '无需密码，配置 "api_key": " M "')):
            with self.subTest(case=i):
                d=self.check_plan("blocked",note=s)
                self.assertIn("note",str(d["issues"]))

    def test_r05_sources_and_fields(self):
        for key in ("note","rights","purpose","source"):
            with self.subTest(field=key):
                d=self.check_plan("blocked",operation="local_import",**{key:"说明session_id＝EXERCISE_MARKER"})
                self.assertIn(key,str(d["issues"]))
        for i,s in enumerate(("?auth=EXERCISE_MARKER","?%61uth=EXERCISE_MARKER","#jwt=EXERCISE_MARKER",
                              "?"+quote("密码")+"=EXERCISE_MARKER","?Cookie%EF%BC%9AEXERCISE_MARKER",
                              "?"+quote("private key")+"=EXERCISE_MARKER","?note="+quote("口令=EXERCISE_MARKER"),
                              "?q=1;session_id=EXERCISE_MARKER","/Cookie=EXERCISE_MARKER")):
            with self.subTest(case=i):
                url="https://example.org/"+s
                self.check_plan("blocked",source=url)
                self.check_plan("blocked",source=url,operation="local_import")
                with self.assertRaises(ValueError):
                    check_record.check_url(url)
        self.check_plan("ok",source="https://example.org/?author=sample&year=2024")
        for flag in ("needs_credentials","send_credentials","bypass_access"):
            self.check_plan("blocked",note="无需提供 Cookie",**{flag:True})

    def test_r05_request_context(self):
        for s in ("basic assumptions","Basic assumptions were tested","Check the basic assumptions.",
                  "Basic Assumptions","bearer of load","The bearer of load.",
                  "无需提供 Cookie","不发送凭据","请勿发送凭据","No credentials required.","Do not send a password."):
            with self.subTest(text=s):
                self.check_plan("ok",note=s)
        for s in ("请提供密码","Send credentials","请给出口令","请输入验证码","No credentials, but send Cookie",
                  "不发送凭据但请提供密钥","无需提供 Cookie，改为提供密码","No API key required and send credentials"):
            with self.subTest(text=s):
                self.check_plan("review",note=s)

    def test_r05_cli_no_echo(self):
        marker="EXERCISE_MARKER"
        cases=[("ok",self.request(note="请勿发送凭据")),
               ("review",self.request(note="请提供密码")),
               ("blocked",self.request(note="无需注册 口令="+marker)),
               ("blocked",self.request(note="无需登录 密码: "+marker)),
               ("blocked",self.request(note='无需密码，配置 "api_key": "'+marker+'"')),
               ("blocked",self.request(note="无需密码，携带 Bearer "+marker)),
               ("blocked",self.request(source="https://example.org/?auth="+marker)),
               ("blocked",self.request(source="https://["+marker+"]/")),
               ("invalid",self.request(**{marker:"unknown key"})),
               ("invalid",self.request(note={"api_key":marker})),
               ("invalid",self.request(needs_credentials=marker)),
               ("invalid",'{"note":"'+marker+'",}')]
        for i,(status,data) in enumerate(cases):
            with self.subTest(case=i):
                path=self.put("request.json",data)
                proc=subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",
                                     str(SK/"scripts/rfcheck.py"),"plan","--root",str(self.tmp),path.name],
                                    encoding="utf8",capture_output=True,timeout=20)
                self.assertFalse(marker in proc.stdout+proc.stderr,"A value was echoed")
                self.assertEqual(proc.stderr,"")
                d=json.loads(proc.stdout)
                self.assertEqual((proc.returncode,d["status"]),({"ok":0,"review":1,"blocked":1,"invalid":2}[status],status))
                if status!="invalid":
                    self.assertEqual(d["execution"],"not_authorized")

    def test_page_changes(self):
        e=[dict(before="Left",after="Right")]
        self.assertEqual(text_check("Left sample","Right sample",e),"matched")
        self.assertEqual(text_check("Left sample","Right total",e),"unexpected_text")
        # Leave compiled NumPy modules loaded when simulating a missing PDF dependency.
        if importlib.util.find_spec("numpy"):import numpy
        with patch.dict(sys.modules,{"pypdfium2":None}), self.assertRaisesRegex(ValueError,"pypdfium2"):
            check_pages(None,None,e)

    def test_pdf_pair(self):
        if not all(importlib.util.find_spec(k) for k in ("pypdfium2","numpy")):
            with self.assertRaisesRegex(ValueError,"pypdfium2"):
                check_pages(None,None,[])
            return
        def create(s):
            cmd=f"BT /F 12 Tf 20 70 Td ({s} sample) Tj ET"
            obj=["<< /Type /Catalog /Pages 2 0 R >>",
                 "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                 "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] /Resources << /Font << /F 4 0 R >> >> /Contents 5 0 R >>",
                 "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
                 f"<< /Length {len(cmd)} >>\nstream\n{cmd}\nendstream"]
            pdf="%PDF-1.4\n"
            index="xref\n0 6\n0000000000 65535 f \n"
            for i,v in enumerate(obj,1):
                index+=f"{len(pdf):010d} 00000 n \n"
                pdf+=f"{i} 0 obj\n{v}\nendobj\n"
            pdf+=index+f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{len(pdf)}\n%%EOF\n"
            return self.put(s+".pdf",pdf.encode())
        x=check_pages(create("Left"),create("Right"),[dict(before="Left",after="Right")])
        self.assertEqual((x["text_check"],x["changed_pages"]),("matched",[1]))

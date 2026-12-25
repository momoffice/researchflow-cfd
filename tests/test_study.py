"""R14–16. Integrate CSV metadata, signal probes, calculations and Origin tables."""
import csv
import io
import math
import sys
import subprocess
import json
from types import SimpleNamespace
from test_phase2 import Local, SK
from rfsampling import read_series, number, check_dt
from rfanalysis import run_analysis, origin_table


def write(path,rows):
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def levels(kind="grid",n=3):
    out=[]
    for j in range(n):
        h=2**j
        mesh=0 if kind=="timestep" else j
        out.append(dict(purpose="exercise",run=f"run{j}",case="a",mesh=f"m{mesh}",cells=512000//8**mesh,
                        solver_dt_s=.001 if kind=="grid" else .001*h,save_dt_s=.008,start_s=0,end_s=.504,
                        probe="P1",metric="fluctuation_rms",unit="mm",method="VoF50",dimension=3,
                        domain_measure=.512,family="G",refinement="systematic",value=10+h*h,uncertainty=.01))
    return out


class Studies(Local):
    def run_table(self,rows,kind="grid",purpose="exercise",zero_tol=0):
        p=write(self.tmp/"study.csv",rows)
        args=SimpleNamespace(action=kind,purpose=purpose,file=[p.name],zero_tol=zero_tol)
        return run_analysis(self.tmp,p,args)

    def test_3d_scale(self):
        doc=self.run_table(levels()[::-1])
        self.assertEqual(doc["status"],"ok")
        self.assertEqual(doc["rows"][0]["record"],3)
        self.assertAlmostEqual(doc["rows"][0]["h"],.01)
        self.assertAlmostEqual(doc["triplets"][0]["p"],2)
        self.assertAlmostEqual(doc["triplets"][0]["extrapolated"],10)
        self.assertAlmostEqual(doc["pairs"][0]["relative_pct"],300/11)
        self.assertEqual(doc["pairs"][0]["fine_minus_coarse"],-3)
        self.assertEqual(doc["independence"],"not_assessed")

    def test_unequal_relative_2d(self):
        rows=levels()
        for row,c,v in zip(rows,[18000,8000,4500],[6.063,5.972,5.863]):
            del row["domain_measure"],row["uncertainty"]
            row.update(dimension=2,cells=c,value=v)
        d=self.run_table(rows)
        self.assertEqual(d["scale_unit"],"relative")
        self.assertAlmostEqual(d["triplets"][0]["p"],1.5339690206,places=8)
        self.assertEqual(d["status"],"review")

    def test_all_four(self):
        doc=self.run_table(levels(n=4))
        self.assertEqual(len(doc["pairs"]),3)
        self.assertEqual(len(doc["triplets"]),2)
        self.assertEqual(doc["triplets"][1]["runs"],["run1","run2","run3"])

    def test_two_grids(self):
        d=self.run_table(levels(n=2))
        self.assertEqual(len(d["pairs"]),1)
        self.assertEqual(d["triplets"],[])
        self.assertEqual(d["status"],"review")

    def test_local(self):
        rows=levels()
        for r in rows:r.update(refinement="local")
        self.assertEqual(self.run_table(rows)["triplets"],[])

    def test_fixed_local_size(self):
        rows=levels()
        for r in rows:r.update(local_h_m=.001)
        self.assertEqual(self.run_table(rows)["triplets"],[])

    def test_missing_dimension(self):
        rows=levels()
        for r in rows:del r["dimension"],r["domain_measure"]
        d=self.run_table(rows)
        self.assertEqual((d["triplets"],d["pairs"][0]["ratio"]),([],None))

    def test_missing_family(self):
        rows=levels()
        for r in rows:del r["family"]
        self.assertEqual(self.run_table(rows)["triplets"],[])

    def test_resolution_floor(self):
        rows=levels()
        rows[0]["value"]=0.00001
        d=self.run_table(rows,zero_tol=.1)
        self.assertIsNone(d["pairs"][0]["relative_pct"])
        self.assertFalse(d["triplets"][0]["eligible"])

    def test_sign_reversal(self):
        rows=levels()
        rows[0]["value"]=16
        d=self.run_table(rows)
        self.assertEqual(d["triplets"][0]["code"],"oscillatory")
        self.assertEqual(d["status"],"review")

    def test_nonnegative(self):
        for key in ("rms","fluctuation_rms","peak_to_peak","均方根"):
            rows=levels()
            for r in rows:r.update(metric=key,value=-r["value"])
            with self.subTest(k=key),self.assertRaises(ValueError):self.run_table(rows)
    def test_negative_extrapolation(self):
        rows=levels()
        for row,v in zip(rows,[1,7,31]):row["value"]=v
        d=self.run_table(rows)
        self.assertFalse(d["triplets"][0]["eligible"])
        self.assertIsNone(d["triplets"][0]["gci_fine_pct"])
    def test_allow_negative_mean(self):
        rows=levels()
        for row in rows:row.update(metric="mean",value=-row["value"])
        d=self.run_table(rows)
        self.assertTrue(d["triplets"][0]["eligible"])
    def test_nyquist_summary(self):
        for metric in ("peak_hz","主频","peak_frequency_hz","FFT peak Hz","dominant frequency"):
            rows=levels("timestep")
            for row in rows:row.update(metric=metric,unit="Hz",save_dt_s=.04)
            with self.subTest(m=metric),self.assertRaises(ValueError):self.run_table(rows,"timestep")
    def test_peak_summary_gci(self):
        rows=levels()
        for row in rows:row.update(metric="peak_frequency_hz",unit="Hz")
        self.assertEqual(self.run_table(rows)["triplets"],[])

    def test_peak_alias_nyquist(self):
        for name in ("主频（Hz）","FFT peak frequency","FFT峰频","ＦＦＴ 主频 [Ｈｚ]"):
            rows=levels()
            for row in rows:row.update(metric=name,unit="Hz",save_dt_s=.1)
            with self.subTest(metric=name),self.assertRaisesRegex(ValueError,"奈奎斯特"):
                self.run_table(rows)

    def test_peak_alias_no_gci(self):
        for name in ("峰值频率（Hz）","FFT peak frequency","FFT dominant freq [Hz]"):
            rows=levels()
            for row in rows:row.update(metric=name,unit="Hz")
            d=self.run_table(rows)
            self.assertEqual((d["status"],d["triplets"]),("review",[]))
            self.assertTrue(any("格点" in w for w in d["warnings"]))

    def test_unknown_hz_keeps_pairs_and_withholds_gci(self):
        for mode in ("grid","timestep"):
            rows=levels(mode)
            for row in rows:row.update(metric="motor rotation rate",unit="Hz",save_dt_s=.1)
            d=self.run_table(rows,mode)
            self.assertEqual((d["status"],len(d["pairs"]),d["triplets"]),("review",2,[]))
            self.assertTrue(any("Hz" in w and "峰频" in w for w in d["warnings"]))

    def test_frequency_unit(self):
        rows=levels()
        for row in rows:row.update(metric="peak_hz",unit="m")
        with self.assertRaises(ValueError):self.run_table(rows)
    def test_noise_bound(self):
        rows=levels()
        rows[1]["uncertainty"]=3
        d=self.run_table(rows)
        self.assertFalse(d["pairs"][0]["exceeds_combined_bound"])
        self.assertIsNone(d["triplets"][0]["p"])

    def test_no_timestep_gci(self):
        d=self.run_table(levels("timestep")[::-1],"timestep")
        self.assertEqual([r["save_stride"] for r in d["rows"]],[8,4,2])
        self.assertEqual(d["pairs"][0]["ratio"],2)
        self.assertEqual(d["triplets"],[])
        self.assertAlmostEqual(d["pairs"][1]["relative_pct"],1200/14)

    def test_control_changes(self):
        for kind,key,new in [
            ("grid","solver_dt_s",.0005),("timestep","mesh","other"),("timestep","cells",500000),
            ("grid","probe","P2"),("grid","case","B"),("grid","family","G2"),("grid","unit","cm"),
            ("grid","metric","mean"),("grid","method","VOF90"),("grid","domain_measure",.501),
            ("timestep","start_s",.008),("grid","end_s",.496),("timestep","save_dt_s",.016)]:
            with self.subTest(k=key):
                rows=levels(kind)
                rows[-1][key]=new
                d=self.run_table(rows,kind)
                self.assertEqual((d["status"],d["conflicts"],d["pairs"],d["triplets"]),("blocked",[key],[],[]))

    def test_hidden_parameter(self):
        rows=levels()
        for i,r in enumerate(rows):r["angle_deg"]=i
        self.assertEqual(self.run_table(rows)["conflicts"],["angle_deg"])

    def test_invalid_study(self):
        for key,bad in [("cells","3.2"),("cells",0),("cells",512000),("dimension",1),("run","run0"),
                        ("uncertainty",-1),("case","未知"),("start_s",1),("value","inf"),
                        ("value","-1e-350"),("value","nan"),("solver_dt_s",0),("purpose","research")]:
            rows=levels()
            rows[-1][key]=bad
            with self.subTest(key=key,bad=bad),self.assertRaises(ValueError):self.run_table(rows)

    def test_output_cannot_be_input(self):
        rows=levels()
        for r in rows:r.update(p="=1+2")
        with self.assertRaises(ValueError):self.run_table(rows)

    def test_study_csv(self):
        d=self.run_table(levels())
        data=list(csv.DictReader(io.StringIO(origin_table(d,"csv"))))
        self.assertEqual(len(data),3)
        self.assertAlmostEqual(float(data[0]["p"]),2)
        self.assertEqual(data[1]["gci_fine_pct"],"")
        self.assertEqual(data[2]["relative_pct"],"")
        self.assertEqual(data[0]["purpose"],"exercise")

    def signals(self,kind,metric="fluctuation_rms"):
        rows=levels(kind)
        for j,r in enumerate(rows):
            a=r.pop("value")*math.sqrt(2)
            r.update(metric=metric,series=f"s{j}.csv")
            write(self.tmp/r["series"],[dict(time_s=i*.008,value=100+a*math.sin(2*math.pi*i/8)) for i in range(64)])
        return rows

    def test_raw_grid(self):
        d=self.run_table(self.signals("grid"))
        self.assertAlmostEqual(d["triplets"][0]["p"],2)
        self.assertAlmostEqual(d["triplets"][0]["extrapolated"],10)
        self.assertEqual(d["rows"][0]["axis"]["sample_count"],64)

    def test_raw_time(self):
        d=self.run_table(self.signals("timestep"),"timestep")
        self.assertAlmostEqual(d["pairs"][0]["relative_pct"],300/11)
        self.assertAlmostEqual(d["rows"][1]["value"],14)
        self.assertEqual(d["value_unit"],"mm")

    def test_peak_no_gci(self):
        d=self.run_table(self.signals("grid","peak_hz"))
        self.assertEqual(d["value_unit"],"Hz")
        self.assertAlmostEqual(d["rows"][1]["value"],125/8)
        self.assertEqual(d["triplets"],[])

    def test_not_same_signal_twice(self):
        rows=self.signals("grid")
        rows[2]["series"]=rows[1]["series"]
        with self.assertRaisesRegex(ValueError,"相同的时序"):self.run_table(rows)

    def test_path_traversal(self):
        rows=self.signals("grid")
        rows[0]["series"]="../a.csv"
        with self.assertRaises(ValueError):self.run_table(rows)

    def test_no_mix(self):
        rows=self.signals("grid")
        for r in rows:r.update(value=1)
        with self.assertRaises(ValueError):self.run_table(rows)


class Axis(Local):
    def signal(self,t):
        return self.put("v.csv","time_s,value\n"+"".join(f"{x},{j}\n" for j,x in enumerate(t)))

    def test_inclusive(self):
        v,a=read_series(self.signal([.01*j for j in range(12)]),start=.03,end=.07,expected=.01,step=.001)
        self.assertEqual(v,[3,4,5,6,7])
        self.assertAlmostEqual(a["span_s"],.04)
        self.assertAlmostEqual(a["record_length_s"],.05)
        self.assertEqual(a["save_stride"],10)

    def test_imperfect_printing(self):
        _,a=read_series(self.signal([.1,.2,.3000000000001,.4]),expected=.1)
        self.assertEqual(a["sample_count"],4)

    def test_signal_bad(self):
        for times in [[1,2,3],[0,1,2,4],[0,1,0,1],[0,1,1,2],[3,2,1,0],[0,.1,.2,.30001],
                      [0,1,2,"Inf"],[0,1,"",2],[0,1,"NaN",2]]:
            with self.subTest(t=times),self.assertRaises(ValueError):read_series(self.signal(times))

    def test_no_partial_capture(self):
        with self.assertRaises(ValueError):read_series(self.signal([0,1,2,4,5,6,7,8]),start=4,end=8)

    def test_regular_but_wrong_interval(self):
        with self.assertRaises(ValueError):read_series(self.signal([0,2,4,6]),expected=1)

    def test_bad_window(self):
        p=self.signal(range(100))
        for opts in [dict(start=-1),dict(end=100),dict(start=.3),dict(start=98),dict(start=6,end=4)]:
            with self.subTest(opts=opts),self.assertRaises(ValueError):read_series(p,**opts)

    def test_large_save_stride(self):
        with self.assertRaises(ValueError):check_dt(1e-7,.10000005)
        self.assertEqual(check_dt(1e-7,.1),1000000)
    def test_dt_solver_separate(self):
        for a,b in [(0,.1),(.2,.1),(.03,.1),(float("nan"),1),(1,float("inf"))]:
            with self.subTest(a=a,b=b),self.assertRaises(ValueError):check_dt(a,b)

    def test_reject_profile(self):
        for header in ["r/R,value","index,value","time_s,time_s,value","time_s,height","time_s,value,extra"]:
            with self.subTest(h=header),self.assertRaises(ValueError):
                read_series(self.put("s.csv",header+"\n0,0\n1,1\n2,2\n3,3"))

    def test_labels(self):
        p=self.put("s.csv","time_s,value,probe\n0,1,P1\n1,2,P2\n2,3,P1\n3,4,P1")
        with self.assertRaisesRegex(ValueError,"probe"):read_series(p,labels={"probe":"P1"})

    def test_no_deletion(self):
        with self.assertRaises(ValueError):
            read_series(self.put("s.csv","time_s,value\n0,1\n1,2\n\n2,3\n3,4"))

    def test_no_images(self):
        with self.assertRaises(ValueError):read_series(self.put("s.png",b"raw"))

    def test_nonfinite(self):
        for x in ["NaN","NA","-Inf","3,000","1_2","1e330","−.1","1e-900","3s"]:
            with self.subTest(x=x),self.assertRaises(ValueError):number(x,"n")


class Commands(Local):
    def cli(self,cmd,p,*more):
        flags=["--case","demo","--unit","m","--probe","P1","--quantity","h"] if cmd=="fft" else []
        return subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",str(SK/"scripts/rfcheck.py"),cmd,
            "--root",str(self.tmp),p.name,"--purpose","exercise",*flags,*more],capture_output=True,
            encoding="utf8",timeout=12)

    def wave(self):
        return write(self.tmp/"时序 A.csv",[dict(time_s=.01*j,value=5+math.cos(2*math.pi*j/10))
                                             for j in range(200)])

    def test_full(self):
        r=self.cli("fft",self.wave(),"--format","full","--solver-dt-s",".001","--save-dt-s",".01",
                   "--band","5","15","--segment","100","--compare-windows")
        self.assertEqual(r.returncode,0,(r.stdout[:250],r.stderr))
        d=json.loads(r.stdout)
        self.assertEqual(d["window_check"]["shift_hz"],0)
        self.assertAlmostEqual(d["spectrum"]["peak_hz"],10)
        self.assertEqual(d["spectrum"]["welch"]["segments"],3)
        self.assertEqual(d["axis"]["save_stride"],10)
        self.assertEqual(len(d["spectrum"]["psd"]),101)

    def test_summary(self):
        r=self.cli("fft",self.wave())
        d=json.loads(r.stdout)
        self.assertEqual(r.returncode,1)
        self.assertNotIn("psd",d["spectrum"])
        self.assertAlmostEqual(d["spectrum"]["nyquist_hz"],50)
        self.assertIsNone(d["axis"]["solver_dt_s"])

    def test_bad_export(self):
        r=self.cli("fft",self.wave(),"--format","welch-csv")
        self.assertEqual((r.returncode,r.stdout),(2,""))
        self.assertEqual(json.loads(r.stderr)["status"],"invalid")

    def test_welch_csv(self):
        r=self.cli("fft",self.wave(),"--segment","100","--format","welch-csv")
        rows=list(csv.DictReader(io.StringIO(r.stdout)))
        self.assertEqual(len(rows),51)
        self.assertEqual(max(rows,key=lambda x:float(x["psd"]))["frequency_hz"],"10.0")
        self.assertEqual(rows[0]["purpose"],"exercise")

    def test_grid_branches(self):
        p=write(self.tmp/"a.csv",levels())
        r=self.cli("grid",p)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue(json.loads(r.stdout)["triplets"][0]["eligible"])

    def test_grid_mixed_no_csv(self):
        rows=levels()
        rows[2]["case"]="other"
        r=self.cli("grid",write(self.tmp/"b.csv",rows),"--format","csv")
        self.assertEqual((r.returncode,r.stdout),(1,""))
        self.assertEqual(json.loads(r.stderr)["status"],"blocked")

    def test_timestep_cli(self):
        r=self.cli("timestep",write(self.tmp/"c.csv",levels("timestep")),"--format","csv")
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertNotIn("gci",r.stdout)
        self.assertEqual(len(r.stdout.splitlines()),4)

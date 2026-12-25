"""Public RF-1.1.0 controls. Synthetic signals, local tables, independent algebra."""
import csv
import io
import json
import math
import struct
import subprocess
import sys
import unittest
from decimal import Decimal, localcontext
from itertools import product
from types import SimpleNamespace

from test_study import Local, SK, levels, write
from rfanalysis import run_analysis, origin_table
import rfgci
from rfgci import estimate
from rfsampling import read_series
from rfspectrum import spectrum, half_check

H = [1., 2., 4.]

# F2 §3.2 uses exact rational refinement ratios and one varying input.
# Name, numerator, denominator, fine-to-coarse results, varying index, zero tolerance.
SENSITIVITY = [
    ("A", 25, 16, [100,105,114], 2, 0.),
    ("B", 253, 128, [10,13,19], 2, 0.),
    ("C", 253, 128, [-1,2,8], 2, 0.),
    ("D", 2, 1, [10,17,41], 0, 9.5),
]


def cosine(i):
    return math.cos(math.tau*i/10)


def time_axis(dt=.01, n=200, start=0.):
    f = struct.Struct("<f")
    def single(x):
        return f.unpack(f.pack(x))[0]
    times = [single(start)]
    for _ in range(n-1):
        times.append(single(times[-1]+single(dt)))
    return times


class Calculations(Local):
    def table(self, rows, action="grid", **options):
        args = SimpleNamespace(action=action, purpose="exercise", file=["in.csv"], zero_tol=0., **options)
        return run_analysis(self.tmp, write(self.tmp/"in.csv", rows), args)

    def signal(self, name, values, times=None):
        t = times if times is not None else [.01*i for i in range(len(values))]
        return write(self.tmp/name, [dict(time_s=s, value=y) for s,y in zip(t, values, strict=True)])

    def cli(self, action, path, *options, status="review"):
        labels = ["--case","A","--probe","P1","--quantity","pressure","--unit","Pa"] if action=="fft" else []
        proc = subprocess.run([sys.executable,"-IBS" if sys.flags.no_site else "-IB","-X","utf8",str(SK/"scripts/rfcheck.py"),action,
                               "--root",str(self.tmp),path.name,"--purpose","exercise",*labels,*options],
                              encoding="utf8",capture_output=True,timeout=20)
        self.assertEqual(proc.stderr,"")
        d = json.loads(proc.stdout)
        self.assertEqual((proc.returncode,d["status"]),
                         ({"ok":0,"invalid":2,"review":1,"blocked":1}[status],status),proc.stdout[:800])
        return d

    def signals(self, metric, columns, *, times=None, action="grid"):
        rows = levels(action,n=len(columns))
        for j,(r,y) in enumerate(zip(rows,columns)):
            r.pop("value")
            r.update(metric=metric,unit="Pa",series=f"s{j}.csv",save_dt_s=.01,
                     end_s=.01*(len(y)-1),uncertainty=0.)
            if action=="grid":
                r.update(cells=800000//8**j)
            else:
                r.update(solver_dt_s=[.001,.002,.005][j])
            self.signal(r["series"],y,times)
        return rows


class GridChecks(Calculations):
    def meshes(self, sizes, values=(11,14,26,74)):
        rows = levels(n=len(sizes))
        for j,r in enumerate(rows):
            r.update(cells=4096000//8**j,local_h_m=sizes[j],value=values[j],uncertainty=0.)
        return rows

    def test_d01_missing_local_scale_not_verified(self):
        d = self.table(levels())
        self.assertEqual(d["status"],"ok")
        self.assertEqual(d["resolution_source"],"unknown_from_summary")
        self.assertTrue(all(p["scale_check"]=="not_verified" for p in d["pairs"]))

    def test_d01_nonuniform_and_matched(self):
        rows = self.meshes([.001,.0015,.003],[11,12.25,19])
        for counts,want in [([800000,500000,100000],False),([2700000,800000,100000],True)]:
            for row,n in zip(rows,counts):
                row["cells"]=n
            d = self.table(rows)
            t = d["triplets"][0]
            self.assertEqual(t["eligible"],want)
            if want:
                self.assertAlmostEqual(t["gci_fine_pct"],125/11)
                self.assertAlmostEqual(t["extrapolated"],10.)
            else:
                self.assertEqual(t["mismatch_positions"],[1,2])
                for i,expected in enumerate([1.5/(1.6**(1/3))-1,2/(5**(1/3))-1]):
                    self.assertAlmostEqual(d["pairs"][i]["scale_deviation"],expected)

    def test_d01_symmetric_tolerance(self):
        for q,eligible in [(1.05,True),(1/1.05,True),(1.050001,False),(1/1.050001,False)]:
            rows=self.meshes([.001,.002*q,.004*q])
            self.assertEqual(self.table(rows)["triplets"][0]["eligible"],eligible)
            self.assertTrue(self.table(rows,scale_tol=.06)["triplets"][0]["eligible"])
        for tol in [float("nan"),float("inf"),-.01]:
            with self.assertRaises(ValueError):
                self.table(rows,scale_tol=tol)

    def test_d01_triplet_alignment(self):
        for sizes,valid in [([1,3,6,12],[False,True]),([1,2,4,12],[True,False]),
                            ([1,2,6,12],[False,False]),([1,2,4,8],[True,True])]:
            for direction in [1,-1]:
                rows=self.meshes(sizes)[::direction]
                d=self.table(rows)
                out=list(csv.DictReader(io.StringIO(origin_table(d,"csv"))))
                self.assertEqual(len(out),4)
                self.assertEqual(len(d["triplets"]),2)
                self.assertEqual([r["record"] for r in out],list("1234"[::direction]))
                for i,t in enumerate(d["triplets"]):
                    self.assertEqual(t["runs"],[f"run{j}" for j in range(i,i+3)])
                    self.assertEqual(t["records"],list(range(1,5))[::direction][i:i+3])
                    self.assertEqual(t["eligible"],valid[i])
                    if valid[i]:
                        self.assertAlmostEqual(float(out[i]["p"]),2.)
                        self.assertAlmostEqual(float(out[i]["gci_fine_pct"]),[125/11,500/14][i])
                    else:
                        self.assertEqual(d["status"],"review")
                        self.assertEqual(out[i]["code"],"scale_mismatch")
                        for key in ["p","gci_fine_abs","gci_fine_pct","extrapolated","gci_fine_pct_bounds","p_bounds"]:
                            self.assertIsNone(t[key])
                        self.assertEqual([out[i][k] for k in ("p","gci_fine_pct","p_min","gci_fine_abs_max")],[""]*4)
                for r in out[-2:]:
                    self.assertEqual(r["p"]+r["code"]+r["gci_fine_pct"],"")

    def test_d01_physical_lines_with_blank_and_quoted_newline(self):
        rows=levels()[::-1]
        for row in rows:
            row["source"]="two\nlines"
        path=write(self.tmp/"input.csv",rows)
        raw=path.read_text(encoding="utf-8-sig")
        path.write_text(raw.replace("\n","\n\n",1),encoding="utf8")
        d=self.cli("grid",path,status="ok")
        t=d["triplets"][0]
        self.assertEqual(t["records"],[3,2,1])
        self.assertEqual(t["source_lines"],[7,5,3])
        exported=list(csv.DictReader(io.StringIO(origin_table(d,"csv"))))
        self.assertEqual([r["source_line"] for r in exported],["7","5","3"])

    def test_s02_orders(self):
        for last,delta,span in [(74,0,5),(122,1,15/7)]:
            d=self.table(self.meshes([1,2,4,8],[11,14,26,last]))
            check=d["order_checks"][0]
            self.assertEqual(d["status"],"review" if delta else "ok")
            self.assertAlmostEqual(check["delta_p"],delta)
            self.assertEqual(check["drift"],bool(delta))
            self.assertAlmostEqual(check["coarse_interval"][0],14-span)
            self.assertAlmostEqual(check["coarse_interval"][1],14+span)

    def test_s02_no_bridging(self):
        d=self.table(self.meshes([1,2,4,12,24,48],[11,14,26,74,266,1802]))
        self.assertEqual([t["eligible"] for t in d["triplets"]],[True,False,False,True])
        self.assertEqual(d["order_checks"],[])

    def test_d02_formal_order_metadata(self):
        rows=levels()
        for row in rows:
            row.update(formal_order=1.)
        t=self.table(rows)["triplets"][0]
        self.assertEqual(t["conservative_p"],1.)
        with self.assertRaises(ValueError):
            self.table(rows,formal_order=2.)
        rows[-1]["formal_order"]=2
        self.assertEqual(self.table(rows)["conflicts"],["formal_order"])
        for bad in ["",0,-2,"NaN"]:
            rows[-1]["formal_order"]=bad
            with self.assertRaises(ValueError):
                self.table(rows)

    def test_d02_sensitivity_cli(self):
        for name,a,b,values,index,tol in SENSITIVITY:
            # For a two-dimensional domain, sqrt(area / cells) = 1, r, r².
            for v in (.999999,1.,1.000001):
                with self.subTest(case=name,v=v):
                    rows=levels()
                    for j,row in enumerate(rows):
                        row.update(dimension=2,domain_measure=a**4,cells=a**(4-2*j)*b**(2*j),
                                   value=values[j],metric="mean",uncertainty=v if index==j else 0.)
                    status="review" if v>=1 or name in ("C","D") else "ok"
                    data=self.cli("grid",write(self.tmp/"g.csv",rows),"--zero-tol",str(tol),status=status)
                    item=data["triplets"][0]
                    self.assertTrue(item["eligible"])
                    self.assertIs(item["interval_sensitive"],v>=1)
                    self.assertEqual(sum("输入扰动敏感" in w for w in data["warnings"]),int(v>=1))

    def test_d02_cli(self):
        path=write(self.tmp/"grid.csv",levels())
        d=self.cli("grid",path,"--formal-order","1","--scale-tol",".06")
        self.assertEqual(d["triplets"][0]["conservative_safety_factor"],3.)
        self.assertEqual(d["scale_tol"],.06)
        self.cli("grid",path,"--formal-order","inf",status="invalid")

    def test_d02_unstructured_refinement(self):
        rows=levels()
        for r in rows:
            r["mesh_type"]="unstructured"
        self.assertIsNone(self.table(rows)["triplets"][0]["conservative_p"])
        for key,value in [("refinement_method","unstructured"),("fs1_25_applicable","no")]:
            for r in rows:
                r[key]=value
            d=self.table(rows)
            self.assertEqual(d["status"],"review")
            t=d["triplets"][0]
            self.assertAlmostEqual(t["conservative_gci_fine_pct"],300/11)
            self.assertEqual(t["safety_factor_basis"],"requires_review")
            for r in rows:
                del r[key]

    def test_d02_negative_limit_no_bounds(self):
        d=self.table(self.meshes([1,2,4],[1,7,31]))
        t=d["triplets"][0]
        self.assertEqual(t["code"],"negative_limit")
        self.assertIsNone(t["p_bounds"])
        self.assertIsNone(t["gci_fine_pct_bounds"])


class Bounds(unittest.TestCase):
    def test_d02_sensitivity(self):
        for name,a,b,values,index,tol in SENSITIVITY:
            r=a/b
            for v in (.999999,1.,1.000001):
                with self.subTest(case=name,v=v):
                    u=[0.]*3
                    u[index]=v
                    t=estimate([1,r,r*r],values,uncertainty=u,zero_tol=tol)
                    self.assertTrue(t["eligible"])
                    self.assertEqual(t["pct_bounds_status"],dict(C="opposite_signs",D="near_zero").get(name,"estimated"))
                    if name in ("C","D"):
                        self.assertIsNone(t["gci_fine_pct_bounds"])
                        self.assertTrue(any(("异号" if name=="C" else "近零") in w for w in t["warnings"]))
                    if v==1:
                        if name=="A":
                            self.assertAlmostEqual(t["p_bounds"][1]-t["p_bounds"][0],.5,places=13)
                            lo,hi=t["gci_fine_pct_bounds"]
                            self.assertAlmostEqual(hi/lo,5/3,places=13)
                        else:
                            bounds=t["gci_fine_pct_bounds"] if name=="B" else t["gci_fine_abs_bounds"]
                            exact={"B":[28.125,56.25],"C":[2.8125,5.625],"D":[2.5,5.]}[name]
                            for got,want in zip(bounds,exact,strict=True):
                                self.assertAlmostEqual(got,want,places=12)
                    self.assertIs(t["interval_sensitive"],v>=1)
                    self.assertEqual(sum("输入扰动敏感" in w for w in t["warnings"]),int(v>=1))

    def test_d02_adjacent_float_thresholds(self):
        sensitive=rfgci._interval_sensitive
        for span in [math.nextafter(.5,0),.5,math.nextafter(.5,1),.5-4e-13]:
            self.assertTrue(sensitive(span,1.,1.))
        self.assertFalse(sensitive(.5-7.5e-13,1.,1.))
        for lo in (1e-200,1.,1e200):
            for hi in (math.nextafter(2*lo,0),2*lo,math.nextafter(2*lo,math.inf),2*lo*(1-8e-13)):
                self.assertTrue(sensitive(0.,lo,hi))
            self.assertFalse(sensitive(0.,lo,2*lo*(1-1.5e-12)))
        self.assertFalse(sensitive(0.,0.,0.))

    def test_high_order_comparison(self):
        z=estimate([1,1.26,1.26**2],[1.,1.01,1.0665],uncertainty=[0]*3,formal_order=2)
        self.assertAlmostEqual(z["p"],math.log(5.65)/math.log(1.26))
        self.assertAlmostEqual(z["gci_fine_pct"],1.25/4.65)
        self.assertAlmostEqual(z["conservative_gci_fine_pct"],3/(1.26**2-1))
        self.assertEqual(z["asymptotic_range"],"not_verified")
        self.assertEqual(z["safety_factor"],1.25)
        self.assertEqual(z["conservative_safety_factor"],3)
        self.assertEqual(z["conservative_p"],2)
        self.assertGreaterEqual(len(z["warnings"]),3)
        for formal in [None,8]:
            d=estimate([1,1.26,1.26**2],[1.,1.01,1.0665],formal_order=formal)
            self.assertIsNone(d["conservative_p"])

    def test_equal_ratio_full_box(self):
        t=estimate(H,[10,11,15],uncertainty=[.35]*3)
        self.assertTrue(t["interval_sensitive"])
        self.assertAlmostEqual(t["p_bounds"][0],math.log2(33/17))
        self.assertAlmostEqual(t["p_bounds"][1],math.log2(47/3))
        self.assertAlmostEqual(t["gci_fine_pct_bounds"][0],125/506)
        self.assertAlmostEqual(t["gci_fine_pct_bounds"][1],36125/1544)
        self.assertAlmostEqual(t["gci_fine_pct"],125/30)
        # All 27 corners, face centers and the middle, from the equal-ratio formula.
        for i,j,k in product([-1,0,1],repeat=3):
            f,m,c=10+.35*i,11+.35*j,15+.35*k
            q=125*(m-f)**2/(f*(c-2*m+f))
            self.assertLessEqual(t["gci_fine_pct_bounds"][0]-1e-12,q)
            self.assertLessEqual(q,t["gci_fine_pct_bounds"][1]+1e-12)
        self.assertEqual(estimate(H,[10,11,15],uncertainty=[.75]*3)["code"],"unresolved_difference")

    def test_unequal_ratio_signs_and_scales(self):
        for bias,direction in product([10.,-10.],[-1,1]):
            for unit in [1.,1e-230,1e230]:
                h=[1,1.5,3]
                t=estimate(h,[(bias+direction*a*a)*unit for a in h],uncertainty=[.01*unit,.02*unit,.03*unit])
                for a,b in zip(t["p_bounds"],[1.94801321646,2.05274977238]):
                    self.assertAlmostEqual(a,b)
                for a,b in zip(t["gci_fine_abs_bounds"],[1.17430383778,1.32993202935]):
                    self.assertAlmostEqual(a/unit,b)
                expect=[10.665793259,12.101292351] if bias*direction>0 else [13.062334124,14.760621857]
                for a,b in zip(t["gci_fine_pct_bounds"],expect):
                    self.assertAlmostEqual(a,b)

    def test_opposite_signs_interior_min(self):
        t=estimate(H,[1,-1,-9],uncertainty=[.4,0,0])
        self.assertEqual(t["pct_bounds_status"],"opposite_signs")
        self.assertIsNone(t["gci_fine_pct_bounds"])
        self.assertAlmostEqual(t["gci_fine_abs_bounds"][0],.5)
        self.assertAlmostEqual(t["gci_fine_abs_bounds"][1],9/7)
        self.assertAlmostEqual(t["p_bounds"][1],math.log2(5))
        actual=estimate(H,[7/9,-1,-9])["gci_fine_pct"]
        self.assertAlmostEqual(actual,4000/49)
        self.assertLess(actual,min(250/3,4500/49))

    def test_endpoint_near_zero(self):
        for tol in [.8,.9]:
            t=estimate(H,[1,4,16],uncertainty=[.2,0,0],zero_tol=tol)
            self.assertEqual(t["pct_bounds_status"],"near_zero")
            self.assertIsNone(t["gci_fine_pct_bounds"])
            self.assertIsNotNone(t["gci_fine_abs_bounds"])
            self.assertAlmostEqual(t["gci_fine_pct"],125)

    def test_resolution_at_boundaries(self):
        for gap in [math.nextafter(1/32,0.),1/32,math.nextafter(1/32,1.0)]:
            t=estimate(H,[1.,4.,16.],signal_ulps=[gap,0,0],uncertainty=[0]*3)
            self.assertEqual(t["code"],"estimated" if gap<1/32 else "zero_reference")
        for gap in [math.nextafter(1/64,0.),1/64,math.nextafter(1/64,1.)]:
            t=estimate(H,[1.,4.,16.],signal_ulps=[gap,0,0],uncertainty=[0]*3)
            self.assertTrue(t["eligible"])
            self.assertEqual(any("量化" in w for w in t["warnings"]),gap>=1/64)
        t=estimate(H,[10.,11.,15.],signal_ulps=[1/32,0,0])
        self.assertEqual(t["code"],"flat")

    def test_no_bounds_without_input(self):
        t=estimate(H,[11,14,26])
        self.assertIsNone(t["p_bounds"])
        self.assertEqual(t["pct_bounds_status"],"missing_uncertainty")
        z=estimate(H,[11,14,26],uncertainty=[0,0,0])
        self.assertEqual(z["p_bounds"],[2,2])
        self.assertFalse(z["interval_sensitive"])
        self.assertFalse(z["warnings"])

    def test_invalid_bound_inputs(self):
        for opts in [dict(signal_ulps=[-1,0,0]),dict(formal_order=True),dict(formal_order=float("nan")),
                     dict(formal_order=0.),dict(fs_applicable="maybe"),dict(refinement_method="unknown")]:
            with self.assertRaises(ValueError):
                estimate(H,[10,11,15],**opts)

class SignalChecks(Calculations):
    def test_d03_cli(self):
        for amp,expected in [(0.,"review"),(1e-14,"review"),(1.,"ok")]:
            path=self.signal("sig.csv",[100+amp*cosine(i) for i in range(200)])
            d=self.cli("fft",path,"--save-dt-s",".01","--solver-dt-s",".001",status=expected)
            s=d["spectrum"]
            self.assertEqual(s["peak_hz"],10. if amp else None)
            self.assertEqual(s["precision"]["low_precision"],amp!=1.)
            if amp==1:
                self.assertAlmostEqual(s["peak_amplitude"],1.)

    def test_d03_sub_ulp_fourier_component(self):
        # One representable pulse every ten samples gives a real 0.2-ULP component.
        gap=math.ulp(1e15)
        x=[1e15+gap*(i%10==0) for i in range(200)]
        z=spectrum(x,.01,window="boxcar",band=(9,11))
        self.assertEqual(z["peak_hz"],10.)
        self.assertAlmostEqual(z["peak_amplitude"]/gap,.2)
        self.assertTrue(z["precision"]["low_precision"])

    def test_d03_welch_local_resolution(self):
        x=[100+(1e-14 if i<100 else 1)*cosine(i) for i in range(200)]
        z=spectrum(x,.01,segment=100,overlap=0)
        self.assertEqual(z["welch"]["low_precision_segments"],1)
        self.assertEqual(z["welch"]["peak_hz"],10.)
        self.assertTrue(any("Welch" in w and "精度" in w for w in z["warnings"]))

    def test_d03_leading_impulse(self):
        x=[1e-5*cosine(i) for i in range(1000)]
        x[0]=1e12
        z=spectrum(x,.01,detrend="none",segment=100,overlap=0)
        self.assertEqual(z["peak_hz"],10.)
        self.assertAlmostEqual(z["peak_amplitude"],1e-5,places=12)
        self.assertTrue(z["precision"]["low_precision"])

    def test_d03b_degree_and_controls(self):
        for metric in ["fluctuation_rms","peak_to_peak"]:
            for offset,unit,ok in [(1e5,1e-11,False),(0.,1e-11,True),(1e5,1.,True)]:
                columns=[[offset+math.sqrt(2)*a*unit*math.sin(math.tau*(i*.01)/.1)
                          for i in range(200)] for a in [1.,2.,5.]]
                rows=self.signals(metric,columns)
                d=self.table(rows)
                t=d["triplets"][0]
                self.assertEqual(t["eligible"],ok)
                if ok:
                    self.assertAlmostEqual(t["p"],math.log2(3))
                    self.assertAlmostEqual(t["gci_fine_pct"],62.5)
                else:
                    self.assertEqual(t["code"],"zero_reference")
                    self.assertIsNone(t["gci_fine_pct_bounds"])
                    self.assertIsNone(t["extrapolated"])
                    for p in d["pairs"]:
                        self.assertIsNone(p["relative_pct"])
                        self.assertGreater(p["absolute"],0.)
                    self.assertTrue(all(r["precision"]["unresolved"] for r in d["rows"]))

    def test_d03b_zero_mean_cancellation(self):
        for times in [[i/100 for i in range(200)],[i*.01 for i in range(200)]]:
            columns=[[a*math.sin(math.tau*t/.1) for t in times] for a in [100000,102000,108000]]
            d=self.table(self.signals("mean",columns,times=times))
            self.assertEqual(d["triplets"][0]["code"],"zero_reference")
            self.assertTrue(all(r["precision"]["unresolved"] for r in d["rows"]))

    def test_d03b_difference_floor(self):
        columns=[[1e5+math.sqrt(2)*a*math.sin(math.tau*(i*.01)/.1)
                  for i in range(200)] for a in [10.,10.+5e-12,10.+2.5e-11]]
        d=self.table(self.signals("fluctuation_rms",columns))
        self.assertEqual(d["triplets"][0]["code"],"flat")
        self.assertAlmostEqual(d["triplets"][0]["difference_floor"]/math.ulp(1e5),32.)
        self.assertFalse(any(r["precision"]["low_precision"] for r in d["rows"]))
        self.assertIsNone(d["pairs"][0]["relative_pct"])

    def test_d03b_coarse_level_only(self):
        columns=[[v+amp*(-1)**i for i in range(200)] for v,amp in [(0,1),(0,2),(0,5),(1e15,3)]]
        d=self.table(self.signals("fluctuation_rms",columns))
        self.assertEqual([t["code"] for t in d["triplets"]],["estimated","zero_reference"])
        self.assertIsNone(d["pairs"][-1]["relative_pct"])
        self.assertIsNotNone(d["pairs"][0]["relative_pct"])
        self.assertEqual([r["precision"]["unresolved"] for r in d["rows"]],[False]*3+[True])

    def test_d03b_timestep_and_constants(self):
        columns=[[k]*200 for k in [1.,2.,3.]]
        rows=self.signals("peak_to_peak",columns,action="timestep")
        d=self.table(rows,"timestep")
        self.assertEqual(d["triplets"],[])
        self.assertTrue(all(p["relative_pct"] is None for p in d["pairs"]))
        self.assertTrue(any("精度" in w for w in d["warnings"]))

    def test_d03b_use_window_only(self):
        columns=[[1e12]+[a*(-1)**i for i in range(200)] for a in [1e-6,2e-6,5e-6]]
        rows=self.signals("fluctuation_rms",columns)
        for row in rows:
            row["start_s"]=.01
        d=self.table(rows)
        self.assertTrue(d["triplets"][0]["eligible"])
        self.assertEqual(d["rows"][0]["precision"]["input_scale"],1e-6)

    def test_d03b_declared_float32(self):
        columns=[[1e5+a*(-1)**i for i in range(200)] for a in [.015625,.03125,.125]]
        rows=self.signals("fluctuation_rms",columns)
        self.assertTrue(self.table(rows)["triplets"][0]["eligible"])
        d=self.table(rows,value_precision="float32")
        self.assertEqual(d["triplets"][0]["code"],"zero_reference")
        self.assertEqual(d["rows"][0]["precision"]["carrier_ulp"],2**-7)
        with self.assertRaises(ValueError):
            self.table(levels(),value_precision="float32")

    def test_d03b_peak_hz_units(self):
        columns=[[1e15+math.ulp(1e15)*math.cos(math.tau*i*k/200) for i in range(200)]
                 for k in [10,12,14]]
        d=self.table(self.signals("peak_hz",columns))
        self.assertTrue(any("精度" in w for w in d["warnings"]))
        self.assertEqual(d["value_unit"],"Hz")
        self.assertEqual(d["triplets"],[])
        self.assertTrue(all(p["relative_pct"] is not None for p in d["pairs"]))

    def test_d04_compensated_vs_decimal_regression(self):
        x=[1e6*i+1e-7*math.sin(math.tau*5*(.01*i)) for i in range(200)]
        self.assertTrue(all(b>a for a,b in zip(x,x[1:])))
        # 75-digit least-squares fit on actual input floats, then direct DFT.
        with localcontext() as ctx:
            ctx.prec=75
            t=[Decimal(i)-Decimal("99.5") for i in range(200)]
            y=list(map(Decimal.from_float,x))
            mu=sum(y)/200
            slope=sum(v*dt for v,dt in zip(y,t))/sum(dt**2 for dt in t)
            residual=[float(v-mu-slope*dt) for v,dt in zip(y,t)]
        amplitude=math.hypot(*(math.fsum(v*fn(math.tau*i/20) for i,v in enumerate(residual))
                              for fn in (math.cos,math.sin)))/100
        for values in [x,x[::-1]]:
            z=spectrum(values,.01,window="boxcar",detrend="linear",segment=100,overlap=0)
            self.assertAlmostEqual(z["peak_amplitude"]/amplitude,1.,places=8)
            self.assertEqual(z["peak_hz"],5.)
            self.assertTrue(z["precision"]["low_precision"])
            self.assertEqual(z["welch"]["peak_hz"],5.)

    def test_d04_cli_controls(self):
        for amp,status in [(0.,"review"),(1e-7,"review"),(1.,"ok")]:
            path=self.signal("line.csv",[1e6*i+amp*math.sin(math.tau*5*(.01*i)) for i in range(200)])
            d=self.cli("fft",path,"--save-dt-s",".01","--solver-dt-s",".001",
                       "--window","boxcar","--detrend","linear",status=status)
            self.assertEqual(d["spectrum"]["peak_hz"],5. if amp else None)
            self.assertEqual(d["half_check"]["basis"],"linear_residual")
            self.assertGreater(d["halves"][1]["mean"],d["halves"][0]["mean"])
            self.assertFalse(d["half_check"]["mean_shift"])

    def test_d05_ties_upper_lower_and_welch(self):
        x=[math.cos(math.tau*4*i/40)+math.cos(math.tau*12*i/40) for i in range(40)]
        for window in ["hann","boxcar"]:
            for lower,upper,tied in [(0,1,True),(0,math.nextafter(1,0),True),(0,.99,False),
                                     (math.nextafter(1/3,1),1,True),(.34,1,False)]:
                s=spectrum(x,.3,band=(lower,upper),window=window,segment=40)
                for name,entry in [("FFT",s),("Welch",s["welch"])]:
                    self.assertAlmostEqual(entry["peak_hz"],1. if lower==.34 else 1/3)
                    self.assertEqual(any(name in w and "并列" in w for w in s["warnings"]),tied)

    def test_d05_nyquist(self):
        # Both raw amplitudes tie. The higher PSD disambiguates Nyquist.
        s=spectrum([3.,-3.]*32,1/64,band=(31.,math.nextafter(32.,0.)),segment=64)
        self.assertEqual(s["peak_hz"],32.)
        self.assertEqual(s["welch"]["peak_hz"],32.)
        self.assertTrue(any("并列" in w for w in s["warnings"]))

    def test_s01_half_window_controls(self):
        a=[1.,-1.]*50
        flat=[0.]*100
        for second,flags in [(a,(False,False)),([2.,0.]*50,(False,False)),
                             ([4.,2.]*50,(True,False)),([2.5,-2.5]*50,(False,False)),
                             ([2.6,-2.6]*50,(False,True)),(flat,(False,True))]:
            _,d=half_check(a+second,"mean",math.ulp(4.))
            self.assertEqual((d["mean_shift"],d["fluctuation_change"]),flags)
        _,d=half_check(flat+[1.]*100,"mean",math.ulp(1.))
        self.assertEqual((d["mean_shift"],d["fluctuation_change"]),(True,False))
        _,d=half_check(flat+[1.]*100,"mean",.5/64)
        self.assertFalse(d["above_resolution"])
        self.assertFalse(d["mean_shift"])

    def test_s01_odd_cli(self):
        x=[cosine(i)+(10 if i>=100 else 0) for i in range(201)]
        d=self.cli("fft",self.signal("step.csv",x),"--save-dt-s",".01","--solver-dt-s",".001")
        self.assertEqual([h["n"] for h in d["halves"]],[100,101])
        self.assertTrue(d["half_check"]["mean_shift"])
        self.assertTrue(any("半窗" in w for w in d["warnings"]))
        self.assertEqual(d["stationarity"],"not_assessed")

class TimeChecks(Calculations):
    def test_r03_strict_and_compatible(self):
        sig=self.signal("clock.csv",[cosine(i) for i in range(200)],time_axis())
        opts=["--solver-dt-s",".001","--save-dt-s",".01"]
        original=sig.read_bytes()
        d=self.cli("fft",sig,*opts,status="invalid")
        self.assertIn("11",d["reason"])
        self.cli("fft",sig,"--time-model","float32-accumulated",status="invalid")
        d=self.cli("fft",sig,*opts,"--time-model","float32-accumulated","--end-s","1.99")
        self.assertEqual(d["axis"]["first_strict_failure_line"],11)
        self.assertAlmostEqual(d["axis"]["max_interval_error_s"],5.00679016e-8,places=14)
        self.assertAlmostEqual(d["axis"]["max_cumulative_error_s"],1.54018402e-6,places=14)
        self.assertEqual(d["spectrum"]["peak_hz"],10.)
        self.assertEqual(sig.read_bytes(),original)

    def test_r03_both_series_routes(self):
        for kind in ["grid","timestep"]:
            rows=self.signals("fluctuation_rms",[[a*cosine(i) for i in range(200)] for a in [1.,2.,5.]],
                              times=time_axis(),action=kind)
            path=write(self.tmp/"g.csv",rows)
            self.cli(kind,path,status="invalid")
            d=self.cli(kind,path,"--time-model","float32-accumulated")
            self.assertTrue(all(r["axis"]["first_strict_failure_line"]==11 for r in d["rows"]))
            self.assertTrue(any("单精度" in w for w in d["warnings"]))
            if kind=="grid":
                self.assertTrue(d["triplets"][0]["eligible"])

    def test_r03_exact_binary_times(self):
        p=self.signal("binary.csv",[cosine(i) for i in range(200)],time_axis(1/64))
        d=self.cli("fft",p,"--solver-dt-s",str(1/640),"--save-dt-s",str(1/64),status="ok")
        self.assertIsNone(d["axis"]["first_strict_failure_line"])

    def test_r03_declared_clock_rejections(self):
        x=time_axis()
        wrong=x.copy()
        wrong[100]+=2**-22  # Within the loose step bounds, inconsistent with the exact model.
        for times,dt in [(wrong,.01),(x[0:50]+x[51:],.01),(x[:33]+x[32:],.01),
                         (x[::-1],.01),(x[:100]+x[:100],.01),([0,.1,.2,.30001],.1),
                         (time_axis(start=1e5),.01),(time_axis(n=12000),.01)]:
            with self.subTest(n=len(times),time=times[0]), self.assertRaises(ValueError):
                p=self.signal("x.csv",[1.]*len(times),times)
                read_series(p,expected=dt,time_model="float32-accumulated")

    def test_r03_matching_window(self):
        t=time_axis()
        p=self.signal("sig.csv",list(range(200)),t)
        for stop in [1.4,t[140]]:
            v,axis=read_series(p,expected=.01,time_model="float32-accumulated",start=.03,end=stop)
            self.assertEqual(v,list(range(3,141)))
            self.assertEqual(axis["end_s"],t[140])
        with self.assertRaises(ValueError):
            read_series(p,expected=.01,time_model="float32-accumulated",end=1.405)

    def summaries(self,metric):
        rows=levels("timestep")
        for j,r in enumerate(rows):
            source=self.put(f"run{j}.txt",f"run={j}, total={r['value']}, start=0, stop=.8")
            r.update(metric=metric,source=source.name,save_dt_s=r["solver_dt_s"],end_s=.8)
        return rows

    def test_r03_weighted_exceptions(self):
        for name in ["time_weighted_mean","time_integral"]:
            rows=self.summaries(name)
            d=self.table(rows,"timestep")
            self.assertEqual(d["status"],"review")
            self.assertTrue(all(r["save_stride"]==1 and len(r["source_sha256"])==64 for r in d["rows"]))
            for r in rows:
                del r["source"]
            self.assertEqual(self.table(rows,"timestep")["status"],"blocked")

    def test_r03_forbidden_exceptions(self):
        for metric in ["mean","other","rms","fluctuation_rms","peak_to_peak","peak_hz","weighted mean?"]:
            d=self.table(self.summaries(metric),"timestep")
            self.assertEqual((d["status"],d["conflicts"]),("blocked",["save_dt_s"]))
        rows=self.summaries("time_weighted_mean")
        rows[1]["save_dt_s"]*=1+2e-12
        self.assertEqual(self.table(rows,"timestep")["status"],"blocked")
        rows=self.summaries("time_integral")
        rows[0]["source"]="in.csv"
        with self.assertRaises(ValueError):
            self.table(rows,"timestep")

    def test_r03_stride_one_allowed_and_mixed_blocked(self):
        rows=levels("timestep")
        for r in rows:
            r["save_dt_s"]=.004
        d=self.table(rows,"timestep")
        self.assertEqual(d["status"],"ok")
        self.assertEqual([r["save_stride"] for r in d["rows"]],[4,2,1])
        for r,spacing in zip(rows,[.008,.008,.016]):
            r["save_dt_s"]=spacing
        self.assertEqual(self.table(rows,"timestep")["conflicts"],["save_dt_s"])


if __name__=="__main__":
    unittest.main()

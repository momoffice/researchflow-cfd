"""Synthetic evidence for offline readback checks. No physical experiment or COM."""
import struct
import zlib
from test_phase2 import Local,fg


def png():
    def chunk(name,data):
        return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data))
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",1,1,8,0,0,0,0))
            +chunk(b"IDAT",zlib.compress(b"\0\x80"))+chunk(b"IEND",b""))


class Figure110(Local):
    def sample(self,kind="numeric"):
        xdata={"numeric":("Book1_T@1",[.1,.2],"s"),"category":("Book1_L@1",["left","right"],"1"),
               "index":("row_index",[1,2],"1")}
        key,xs,unit=xdata[kind]
        self.source="dataset,case,index,value,unit,x_dataset,x,legend\n"
        for name,label,ys in [("A","cold",[2,3]),("B","warm",[4,6])]:
            for j,(x,y) in enumerate(zip(xs,ys),1):
                self.source+=f"Book1_{name}@1,{label},{j},{y},Pa,{key},{x},{label} run\n"
        env=b"CPYUA 1.1 1\n".ljust(1100,b"\0")+b"\x96\n"
        self.info=dict(purpose="exercise",kind="exercise",transform="direct",graph="G",layer="Layer1",
                       unit="Pa",x_kind=kind,x_unit=unit,project=self.ref("dummy.opju",env),
                       export=self.ref("plot.png",png()))
        self.series=[
            dict(dataset="Book1_A@1",plot="[G]1!1",values=[2,3],case="cold",legend="cold run",unit="Pa"),
            dict(dataset="Book1_B@1",plot="[G]1!2",values=[4,6],case="warm",legend="warm run",unit="Pa")]
        for row in self.series:row.update(x_kind=kind,x_dataset=key,x_values=xs.copy(),x_unit=unit)

    def run_it(self,sheet_index=1):
        log=dict(opening="reopened_copy",origin_version="exercise",book="Book1",sheet="Sheet1",
                 graph="G",layer="Layer1",sheet_index=sheet_index,series=self.series,
                 **{k+"_sha256":self.info[k]["sha256"] for k in ("project","export")})
        self.info.update(source=self.ref("data.csv",self.source),readback=self.ref("log.json",log))
        return fg.figure(self.tmp,self.put("spec.json",self.info),"exercise")

    def test_axes(self):
        for kind in ("numeric","category","index"):
            with self.subTest(kind=kind):
                self.sample(kind)
                self.assertEqual(self.run_it()["status"],"ok")
                self.series[1]["x_values"].reverse()
                out=self.run_it()
                self.assertEqual((out["status"],out["x_axis"]),("blocked","mismatch"))
                self.assertEqual([x["point"] for x in out["issues"]],[1,2])

    def test_independent_conflicts(self):
        for key,value,flag in [("dataset","Book1_B@1","dataset_binding"),("x_dataset","Book1_A@1","x_axis"),
                               ("legend","warm run","legend"),("unit","kPa","units"),("x_unit","ms","units"),
                               ("case","warm","case_labels"),("values",[2,4],"y_axis")]:
            with self.subTest(field=key):
                self.sample()
                self.series[0][key]=value
                d=self.run_it()
                self.assertEqual((d["status"],d[flag]),("blocked","mismatch"))
                self.assertEqual(d["issues"][0]["plot"],"[G]1!1")

    def test_missing_one_column(self):
        self.sample()
        self.series[1].pop("x_unit")
        with self.assertRaises(ValueError):self.run_it()

    def test_missing_whole_axis_and_wrong_y(self):
        self.sample()
        for row in self.series:
            for k in ("x_dataset","x_values","x_kind","x_unit"):row.pop(k)
        self.assertEqual(self.run_it()["status"],"review")
        self.series[0]["values"][1]=0
        self.assertEqual(self.run_it()["status"],"blocked")

    def test_legacy_without_source_x(self):
        self.sample()
        for key in ("x_kind","x_unit"):self.info.pop(key)
        self.source="\n".join(",".join(row.split(",")[:5]) for row in self.source.splitlines())
        for row in self.series:row["legend"]=row["case"]
        self.assertEqual(self.run_it()["status"],"review")

    def test_duplicate_without_missing_labels(self):
        self.sample()
        self.source=self.source.replace("1,4,Pa","1,2,Pa").replace("2,6,Pa","2,3,Pa")
        self.series[1]["values"]=[2,3]
        out=self.run_it()
        self.assertEqual((out["status"],out["identical_groups"]),("review",[["cold","warm"]]))

    def test_missing_labels(self):
        for key in ("case","legend","unit"):
            self.sample()
            for row in self.series:row.pop(key)
            self.assertEqual(self.run_it()["status"],"review")

    def rename_sheet(self,suffix):
        self.source=self.source.replace("@1",suffix)
        for row in self.series:
            for key in ("dataset","x_dataset"):
                row[key]=row[key].replace("@1",suffix)

    def test_native_sheet_names(self):
        for kind in ("numeric","category","index"):
            for idx,suffix in [(1,""),(1,"@1"),(2,"@2")]:
                with self.subTest(kind=kind,sheet=idx,suffix=suffix):
                    self.sample(kind)
                    self.rename_sheet(suffix)
                    self.assertEqual(self.run_it(idx)["status"],"ok")

    def test_sheet_suffixes_not_normalized(self):
        self.sample()
        self.rename_sheet("")
        self.series[0]["dataset"]+="@1"
        self.series[1]["x_dataset"]+="@1"
        out=self.run_it()
        self.assertEqual(out["status"],"blocked")
        self.assertEqual([issue["field"] for issue in out["issues"]],["dataset_binding","x_axis"])

    def test_invalid_sheet_and_book(self):
        for idx,suffix in [(1,"@2"),(2,""),(2,"@1"),(1,"@1@1"),(1,"@01")]:
            with self.subTest(idx=idx,suffix=suffix):
                self.sample()
                self.rename_sheet(suffix)
                with self.assertRaises(ValueError):self.run_it(idx)
        for idx,binding in [(1,"Other_T@1"),(1,"Book1_T@2"),(2,"Book1_T"),(1,"row_index")]:
            with self.subTest(binding=binding):
                self.sample()
                self.rename_sheet("@"+str(idx))
                self.source=self.source.replace("Book1_T@"+str(idx),binding)
                for row in self.series:row["x_dataset"]=binding
                with self.assertRaises(ValueError):self.run_it(idx)

    def test_index_requires_row_binding(self):
        self.sample("index")
        self.series[0]["x_dataset"]="Book1_A@1"
        with self.assertRaises(ValueError):self.run_it()

    def test_equal_x_values_do_not_mask_wrong_binding(self):
        self.sample()
        self.rename_sheet("")
        self.series[0]["x_dataset"]="Book1_U"
        out=self.run_it()
        self.assertEqual(out["status"],"blocked")
        self.assertEqual([i["field"] for i in out["issues"]],["x_axis"])

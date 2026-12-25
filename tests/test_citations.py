"""R17. Synthetic in-memory Word fields, including an EndNote-style multi-record group."""
from pathlib import Path
import sys
import json
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/researchflow-cfd/scripts"))
from rfcitations import audit_citations, W

def para(*parts,style="",auto=False):
    p=ET.Element(W+"p")
    if style or auto:
        props=ET.SubElement(p,W+"pPr")
        if style:ET.SubElement(props,W+"pStyle",{W+"val":style})
        if auto:ET.SubElement(props,W+"numPr")
    for part in parts:
        if isinstance(part,ET.Element):p.append(part)
        else:ET.SubElement(ET.SubElement(p,W+"r"),W+"t").text=part
    return p


def mark(flag):
    run=ET.Element(W+"r")
    ET.SubElement(run,W+"fldChar",{W+"fldCharType":flag})
    return run


def instr(code):
    run=ET.Element(W+"r")
    ET.SubElement(run,W+"instrText").text=code
    return run


def field(code,result):
    return (mark("begin"),instr(code[:9]),instr(code[9:]),mark("separate"),result,mark("end"))


def simple(code,result):
    item=ET.Element(W+"fldSimple",{W+"instr":code})
    ET.SubElement(ET.SubElement(item,W+"r"),W+"t").text=result
    return item


def cite(ids=(8,),display="[1]",title="Test"):
    rows=[]
    for j,i in enumerate(ids):
        value=f"<DisplayText>{display}</DisplayText>" if j==0 else ""
        rows.append(f"<Cite><RecNum>{i}</RecNum>{value}<record><rec-number>{i}</rec-number>"
                    f"<titles><title>{title} {i}</title></titles><dates><year>2020</year>"
                    f"</dates></record></Cite>")
    return " ADDIN EN.CITE <EndNote>"+"".join(rows)+"</EndNote>"


def audit(*ps):
    root=ET.Element(W+"document")
    body=ET.SubElement(root,W+"body")
    for p in ps:body.append(p if isinstance(p,ET.Element) else para(p))
    before=ET.tostring(root)
    report=audit_citations(root)
    assert ET.tostring(root)==before
    json.dumps(report,ensure_ascii=False,allow_nan=False)
    return report


class Numbered(unittest.TestCase):
    def test_plain_range(self):
        result=audit("Smith et al. [1, 2–4; 5].","References",
                     "[1] A","2. B","3) C","(4) D","[5] E")
        self.assertEqual(result["issues"]+result["warnings"],[])
        self.assertEqual(result["cited"],list(range(1,6)))

    def test_bracket_to_bracket(self):
        d=audit("Reproduced [1]–[3].","References","[1] A","[2] B","[3] C")
        self.assertEqual(d["cited"],[1,2,3])

    def test_split_text_and_positions(self):
        d=audit("",para("Smith [","1","] and [2]"),"See [1].","References","[1] A","[2] B")
        self.assertEqual(d["citation_paragraphs"],{"1":[2,3],"2":[2]})
        self.assertEqual(d["reference_paragraphs"],{"1":[5],"2":[6]})

    def test_chinese(self):
        d=audit("式 [8] 和 [9] 与文献［1，2］吻合。","参考文献","［1］ 甲","［2］乙")
        self.assertEqual(d["cited"],[1,2])

    def test_equation_chain(self):
        d=audit("Eqs. [1] and [2], [3] and [4] are used in [5].",
                "Equation [6] and Fig. [7]. Table [8]. The interval [0,1]. See also [9].")
        self.assertEqual(d["cited"],[5,9])

    def test_reference_heading(self):
        d=audit("A [1].","5. References:","1.Smith","Appendix A","Cited [2]")
        self.assertEqual(d["missing"],[2])
        self.assertEqual(d["listed"],[1])

    def test_bib_style(self):
        d=audit("Test [1].",para("1. Smith",style="EndNoteBibliography"))
        self.assertEqual(d["issues"]+d["warnings"],[])

    def test_duplicate_number(self):
        d=audit("A [1].","References","[1] A.","1. B.")
        self.assertEqual(d["duplicate_numbers"],[1])
        self.assertTrue(d["issues"])

    def test_number_gap(self):
        d=audit("A [1,15–17].","References","[1] Smith")
        self.assertEqual(d["numbering_gaps"],list(range(2,15)))
        self.assertEqual(d["missing"],[15,16,17])
        self.assertEqual(len(d["issues"]),3)

    def test_duplicate_doi(self):
        d=audit("A [1,2].","References","[1] Paper doi:10.1234/Test.",
                "[2] Item https://doi.org/10.1234/test")
        self.assertTrue(any("相同 DOI" in w for w in d["warnings"]))

    def test_duplicate_bibliography_entry(self):
        d=audit("A [1,2].","References","[1] A study in fluids.","[2] A study in fluids.")
        self.assertTrue(any("条目" in w for w in d["warnings"]))

    def test_duplicate_group(self):
        self.assertTrue(audit("Test [1,2,2]","References","1. A","2. B")["issues"])

    def test_bad_ranges(self):
        for s in ("1-9999","3-1","0","2,","1–","900000000"):
            with self.subTest(s=s):
                d=audit(f"Ref [{s}].","References","1. A")
                self.assertEqual(d["cited"],[])
                self.assertTrue(d["warnings"])

    def test_extra(self):
        d=audit("Smith [1]","References","[1] A","[2] B")
        self.assertEqual(d["uncited"],[2])
        self.assertTrue(d["warnings"])

    def test_unsupported(self):
        d=audit("Smith (2015)","References",para("Smith. 2015. A result.",auto=True))
        self.assertFalse(d["issues"])
        self.assertTrue(d["warnings"])
        self.assertFalse(d["online_verified"])
        self.assertEqual(d["citation_support"],"not_assessed")

    def test_hidden_deleted(self):
        hidden=ET.Element(W+"r")
        ET.SubElement(ET.SubElement(hidden,W+"rPr"),W+"vanish")
        ET.SubElement(hidden,W+"t").text="[99]"
        deleted=ET.Element(W+"del")
        deleted.append(para("[97]")[0])
        d=audit(para("See [1]",hidden,deleted),"References","[1] X")
        self.assertEqual(d["cited"],[1])


class Fields(unittest.TestCase):
    @staticmethod
    def group(ids,display,library="example"):
        code=cite(ids,display).replace("<record>",'<record><foreign-keys><key db-id="'+library+'"/></foreign-keys>')
        return para(*field(code,display))

    def test_merged_conflict_with_single_in_either_order(self):
        a=self.group((10,),"[2]")
        b=self.group((20,99),"[1, 2]")
        for x,y in ((a,b),(b,a)):
            result=audit(x,y,"References","1. A","2. B")
            self.assertTrue(any("合并" in s for s in result["issues"]))

    def test_merged_reordered_records_are_not_ordinal(self):
        a=self.group((10,),"[2]")
        for seq in [(20,10),(10,20)]:
            result=audit(a,self.group(seq,"[1,2]"),"References","1. A","2. B")
            self.assertFalse(result["issues"]+result["warnings"])

    def test_merged_same_numbers_incompatible_sets(self):
        a=self.group((10,20),"[1,2]")
        result=audit(a,self.group((10,99),"[1, 2]"),"References","1. A","2. B")
        self.assertTrue(any("合并" in s for s in result["issues"]))
        result=audit(a,self.group((20,10),"[1, 2]"),"References","1. A","2. B")
        self.assertFalse(result["issues"]+result["warnings"])

    def test_merged_library_or_metadata_uncertain(self):
        for library in ("other",""):
            result=audit(self.group((10,),"[2]"),self.group((20,99),"[1,2]",library),
                         "References","1. A","2. B")
            self.assertTrue(result["warnings"])
            self.assertFalse(result["issues"])

    def test_merged_ambiguous_bibliography_context(self):
        result=audit(self.group((10,),"[2]"),"References","1. A","2. B","Appendix",
                     self.group((20,99),"[1,2]"),"References","3. C")
        self.assertFalse(any("合并" in s for s in result["issues"]))
        self.assertTrue(any("编号上下文" in s for s in result["warnings"]))

    def test_merged_only_unique_difference_can_propagate(self):
        # Single 1 and group 1+2 require record 20 for 2, absent in group 2+3.
        result=audit(self.group((10,),"[1]"),self.group((20,10),"[1,2]"),
                     self.group((30,99),"[2,3]"),"References","1. A","2. B","3. C")
        self.assertTrue(any("合并" in s for s in result["issues"]))

    def test_multirecord(self):
        d=audit(para("A ",*field(cite((12,13),"[1, 2]"),"[1,2]")),
                para(*field(" ADDIN EN.REFLIST ","1. B\n2. C")))
        self.assertEqual(d["cited"],[1,2])
        self.assertEqual(d["endnote_cite_fields"],1)
        self.assertEqual(d["endnote_reflist_fields"],1)
        self.assertEqual(d["endnote_records"],2)
        self.assertEqual(d["warnings"]+d["issues"],[])

    def test_multiline_bib(self):
        d=audit(para("A ",*field(cite((12,13),"[1, 2]"),"[1,2]")),
                para(mark("begin"),instr("ADDIN EN.REFLIST"),mark("separate"),"1. B"),
                "2. C",para(mark("end")))
        self.assertEqual(d["listed"],[1,2])
        self.assertEqual(d["warnings"]+d["issues"],[])

    def test_simple_fields(self):
        d=audit(para(simple(cite(),"[1]")),para(simple("SEQ Fig. ","2")),
                para(simple("ADDIN EN.REFLIST","1. B")))
        self.assertEqual(d["cited"],[1])
        self.assertEqual(d["endnote_records"],1)
        self.assertEqual(d["issues"],[])

    def test_field_split_result(self):
        d=audit(para(mark("begin"),instr(cite()),mark("separate"),"[","1","]",mark("end")),
                "References","[1] Smith")
        self.assertEqual(d["issues"]+d["warnings"],[])

    def test_word_field(self):
        d=audit(para(simple(' CITATION key ','[1]')),para(simple(' BIBLIOGRAPHY ','[1] Word citation')))
        self.assertEqual(d["issues"]+d["warnings"],[])

    def test_unsupported_field(self):
        d=audit(para(*field(cite(display="(Smith, 2014)"),"(Smith, 2014)")))
        self.assertTrue(d["warnings"])
        self.assertFalse(d["cited"])

    def test_split_fields_unsupported(self):
        d=audit(para(simple("ADDIN EN.CITE","[1]")),"References","1. A")
        self.assertTrue(d["warnings"])
        self.assertEqual(d["endnote_records"],0)

    def test_bad_metadata(self):
        for code in ("ADDIN EN.CITE <EndNote>",
                     "ADDIN EN.CITE <!DOCTYPE x><EndNote></EndNote>",
                     "ADDIN EN.CITE <EndNote></EndNote>"):
            with self.subTest(code=code):
                d=audit(para(*field(code,"[1]")),"References","1. A")
                self.assertTrue(d["issues"])

    def test_broken_field(self):
        for p in [para(mark("begin"),instr(cite())),para(mark("end")),para(mark("separate")),
                  para(mark("begin"),instr(cite()),mark("end")),para(instr(cite()))]:
            with self.subTest(markup=ET.tostring(p)):
                self.assertTrue(audit(p)["issues"])

    def test_stale_display(self):
        d=audit(para(*field(cite(display="[2]"),"[1]")),"References","1. A")
        self.assertTrue(any("DisplayText" in x for x in d["issues"]))

    def test_record_count(self):
        d=audit(para(*field(cite((4,5)),"[1]")),"References","1. A")
        self.assertTrue(any("记录数" in x for x in d["issues"]))

    def test_record_key(self):
        d=audit(para(*field(cite().replace(">8</RecNum>",">9</RecNum>"),"[1]")),"References","1. A")
        self.assertTrue(any("RecNum" in x for x in d["issues"]))

    def test_same_number_conflict(self):
        d=audit(para(*field(cite((5,)),"[1]")),para(*field(cite((6,)),"[1]")),"References","1. A")
        self.assertTrue(any("不同 EndNote" in x for x in d["issues"]))

    def test_same_record_conflict(self):
        d=audit(para(*field(cite(),"[1]")),para(*field(cite(display="[2]"),"[2]")),
                "References","1. A","2. B")
        self.assertTrue(any("多个引文" in x for x in d["issues"]))

    def test_title_conflict(self):
        d=audit(para(*field(cite(title="A"),"[1]")),para(*field(cite(title="B"),"[1]")),"References","1. A")
        self.assertTrue(any("不同题名" in x for x in d["issues"]))

    def test_concordant_repeated_field(self):
        d=audit(para(*field(cite(),"[1]")),para(*field(cite(),"[1]")),"References","1. A")
        self.assertEqual(d["issues"]+d["warnings"],[])

if __name__=="__main__":
    unittest.main()

"""Exercise-only WordprocessingML samples. No Word API or external resources."""
from pathlib import Path
import sys
import json
import unittest
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/researchflow-cfd/scripts"))
from rfequations import audit_equations

OM='<m:oMath><m:r><m:t>x</m:t></m:r></m:oMath>'
OLE='<w:r><w:object><o:OLEObject ProgID="Equation.DSMT4"/></w:object></w:r>'


def run(text):
    return '<w:r><w:t>'+text+'</w:t></w:r>'


def para(content):
    return '<w:p>'+content+'</w:p>'


def p(t):
    return para(run(t))


def row(number):
    return '<w:tbl><w:tr><w:tc>'+para(OLE)+'</w:tc><w:tc>'+p(number)+'</w:tc></w:tr></w:tbl>'


def field(command,val):
    return '<w:fldSimple w:instr="'+command+'">'+run(val)+'</w:fldSimple>'


def complex_field(command,val):
    return ('<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
            '<w:r><w:instrText>'+command[:3]+'</w:instrText></w:r>'
            '<w:r><w:instrText>'+command[3:]+'</w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
            +run(val)+'<w:r><w:fldChar w:fldCharType="end"/></w:r>')


def audit(body):
    root=ET.fromstring('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                     'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
                     'xmlns:o="urn:schemas-microsoft-com:office:office"><w:body>'+body+'</w:body></w:document>')
    before=ET.tostring(root)
    data=audit_equations(root)
    if ET.tostring(root)!=before:raise ValueError("Input has been changed")
    json.dumps(data,allow_nan=False)
    return data


class Labels(unittest.TestCase):
    def test_chinese_non_equation_suffix(self):
        for term in ("二阶迎风格式","方式","模式","样式"):
            self.assertEqual(audit(p(term+" (2)"))["equations"]["references"],[])

    def test_chinese_equation_suffix_with_and_without_label(self):
        for term in ("公式","见式","由式","按式","不等式","关系式","表达式"):
            with self.subTest(term=term):
                self.assertEqual(audit(p(term+" (2)"))["equations"]["missing"],[2])
                found=audit(p(term+" (2)")+row("(1)")+row("(2)"))["equations"]
                self.assertEqual(found["references"],[2])
                self.assertEqual(found["missing"],[])

    def test_equation_in_neighbor_cell(self):
        r=audit(row("(1)")+row("(2)")+p("See Eqs. [1] and [2], as shown by Reed [3, 4]."))
        self.assertEqual((r["issues"],r["warnings"]),([],[]))
        self.assertEqual(r["mathtype"],2)
        self.assertEqual(r["equations"]["references"],[1,2])
        self.assertEqual(r["equations"]["definitions"][1]["paragraph"],4)
    def test_inline_object_without_number(self):
        r=audit(para(run("Where ")+OLE+run(" denotes flow.")))
        self.assertEqual(r["equations"]["numbers"],[])
        self.assertEqual(r["issues"],[])
    def test_omml_with_number(self):
        r=audit(para(OM+run("（1）"))+p("公式（1）给出动量守恒。"))
        self.assertEqual((r["omml"],r["equations"]["references"],r["equations"]["numbers"]),(1,[1],[1]))
    def test_seq(self):
        r=audit(para(OM+field(" SEQ Equation \\* ARABIC ","1"))+p("See Equation (1)."))
        self.assertEqual(r["equations"]["numbers"],[1])
        self.assertEqual(r["equations"]["duplicates"],[])
    def test_numbered_equation_caption(self):
        r=audit(para(run("Fig. ")+field("SEQ Fig.","1")+run(" Flow contours."))+p("Figure 1 presents the flow."))
        self.assertEqual((r["figures"]["references"],r["figures"]["numbers"]),([1],[1]))
        self.assertFalse(r["warnings"])
    def test_number_cache(self):
        r=audit(para(run("Table ")+complex_field("SEQ Table \\* ARABIC","1")+run(" Methods"))+p("Table 1 lists methods."))
        self.assertEqual(r["tables"]["references"],[1])
        self.assertEqual(r["tables"]["missing"],[])
    def test_style_identification(self):
        r=audit(para('<w:pPr><w:pStyle w:val="Caption"/></w:pPr>'+run("Figure 1 temperature response"))+p("See Fig. 1."))
        self.assertEqual(r["figures"]["numbers"],[1])
        self.assertFalse(r["warnings"])
    def test_split_caption(self):
        style='<w:pPr><w:pStyle w:val="af4"/></w:pPr>'
        r=audit(para(style+run("Figure ")+field("SEQ Figure","1")+run(" contours"))+p("Figure 1 shows this.")+para(style+run("and grid.")))
        self.assertTrue(any("第 3 段" in s for s in r["warnings"]))
    def test_numbered_but_no_caption(self):
        r=audit(p("The results follow Fig. 6 and Table 2."))
        self.assertEqual(r["tables"]["missing"],[2])
        self.assertEqual(r["figures"]["missing"],[6])
    def test_duplicate_gap(self):
        r=audit(row("(1)")+row("(3)")+row("(3)"))
        self.assertEqual(r["equations"]["duplicates"],[3])
        self.assertEqual(r["equations"]["gaps"],[2])
        self.assertTrue(r["issues"])
    def test_formula(self):
        self.assertEqual(audit(p("See Formula (1)."))["equations"]["references"],[1])
    def test_panel_range(self):
        r=audit(p("See Fig. 1(a–d)."))
        self.assertEqual(r["figures"]["references"],[1])
        self.assertTrue(any("子编号" in msg for msg in r["warnings"]))
    def test_compact_label(self):
        self.assertEqual(audit(p("See Fig2 and Fig3."))["figures"]["references"],[2,3])
    def test_range(self):
        r=audit(p("Eqs. (1)–(4) and (6), Figs. 2 to 6 and Tables 1, 2 and 4."))
        self.assertEqual(r["equations"]["references"],[1,2,3,4,6])
        self.assertEqual(r["figures"]["references"],[2,3,4,5,6])
        self.assertEqual(r["tables"]["references"],[1,2,4])
    def test_bracket_range(self):
        r=audit(p("Eqs. [1, 3–5] are under discussion [67]."))
        self.assertEqual(r["equations"]["references"],[1,3,4,5])
    def test_no_inline_reference_capture(self):
        r=audit(p("The equation of motion was solved [1–3]. Refer to Eq. (5), [4] and [6]."))
        self.assertEqual(r["equations"]["references"],[5])
    def test_unsupported(self):
        for label in ["Table IV", "Figure S2", "Eq. (3.1)"]:
            with self.subTest(label=label):
                self.assertTrue(audit(p("See "+label))["warnings"])
    def test_bounded_range(self):
        r=audit(p("See Figs. 2–999999."))
        self.assertEqual(r["figures"]["references"],[2,999999])
        self.assertTrue(r["warnings"])
    def test_subfigures(self):
        r=audit(p("Compare Fig. 1(a) with Fig. 1(b)."))
        self.assertEqual(r["figures"]["references"],[1])
        self.assertTrue(r["warnings"])
    def test_unsupported_seq(self):
        r=audit(para(field("SEQ MY_CUSTOM",'1')))
        self.assertTrue(r["warnings"])
    def test_no_cached_seq(self):
        self.assertTrue(audit(para(field("SEQ Equation","")))["warnings"])
    def test_automatic(self):
        self.assertTrue(audit(para('<w:pPr><w:numPr><w:numId w:val="2"/></w:numPr></w:pPr>'+OM))["warnings"])
    def test_order(self):
        self.assertTrue(audit(row("(2)")+row("(1)"))["warnings"])
    def test_unnumbered_row(self):
        r=audit(row("(1)")+row(""))
        self.assertTrue(any("编号" in x for x in r["warnings"]))
    def test_orphaned_label(self):
        self.assertTrue(audit(row("(1)").replace(OLE,""))["warnings"])
    def test_deleted(self):
        r=audit(para('<w:del>'+OM+run(" (1)")+'</w:del>')+p("Equation (2) is valid."))
        self.assertEqual(r["omml"],0)
        self.assertEqual(r["equations"]["missing"],[2])
    def test_uncached_display(self):
        r=audit(para("<m:oMathPara>"+OM+"</m:oMathPara>"))
        self.assertTrue(r["warnings"])


class Bookmarks(unittest.TestCase):
    start='<w:bookmarkStart w:name="_Ref1" w:id="0"/>'
    end='<w:bookmarkEnd w:id="0"/>'
    def test_cross_paragraph(self):
        r=audit(self.start+p("x")+p("y")+self.end+para(complex_field(" REF _Ref1 \\h ","x y")))
        self.assertEqual((r["issues"],r["warnings"]),([],[]))
        self.assertEqual(len(r["cross_references"]),1)
    def test_simple(self):
        r=audit(para(self.start+run("1")+self.end)+para(field("REF _Ref1","1")))
        self.assertFalse(r["issues"])
        self.assertEqual(r["bookmarks"],["_Ref1"])
    def test_stale_number(self):
        self.assertTrue(audit(para(self.start+run("(1)")+self.end)+para(complex_field("REF _Ref1","(2)")))["issues"])
    def test_page_is_not_ref(self):
        r=audit(para(self.start+run("1")+self.end)+para(field("PAGEREF _Ref1","3")))
        self.assertFalse(r["issues"])
    def test_missing(self):
        for code in ["REF missing","PAGEREF missing","NOTEREF missing","REF"]:
            with self.subTest(code=code):
                self.assertTrue(audit(para(field(code,"2")))["issues"])
    def test_field_link(self):
        self.assertTrue(audit(para(complex_field(' HYPERLINK \\l "_missing" ',"here")))["issues"])
    def test_link(self):
        self.assertTrue(audit(para('<w:hyperlink w:anchor="_missing">'+run("here")+'</w:hyperlink>'))["issues"])
    def test_duplicate_id(self):
        self.assertTrue(audit(para(self.start+self.end+self.start+self.end))["issues"])
    def test_unpaired(self):
        for mark in [self.start,self.end]:
            self.assertTrue(audit(para(mark))["issues"])
    def test_error_text(self):
        for text in ["Error! Reference source not found.","错误!未找到引用源。","错误！未定义书签"]:
            self.assertTrue(audit(p(text))["issues"])
    def test_hidden_field_no_target(self):
        self.assertTrue(audit(para(self.start+self.end+field("REF _Ref1","")))["warnings"])
    def test_no_external_target(self):
        r=audit(para(complex_field('HYPERLINK "https://example.org/"',"REF _Ref1")))
        self.assertFalse(r["cross_references"])

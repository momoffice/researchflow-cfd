"""R17. Small in-memory DOCX exercises. Never edit an original manuscript."""
import io
import subprocess
import sys
import json
import zipfile
from types import SimpleNamespace
from test_phase2 import Local, SK
from rfdocx import Document, MAIN, CT, PK, W, O, R, M
from rfword import execute, inspect_word, compare_docs, safe_destination, recommendations

MAINREL="word/_rels/document.xml.rels"
BASE="<w:p><w:r><w:t>The results shows that the level increased by 5%.</w:t></w:r></w:p>"
BEG='<w:r><w:fldChar w:fldCharType="begin"/></w:r>'
CODE='<w:r><w:instrText> ADDIN EN.CITE </w:instrText></w:r>'
SEP='<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
END='<w:r><w:fldChar w:fldCharType="end"/></w:r>'
CTYPES=f'<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="bin" ContentType="application/vnd.openxmlformats-officedocument.oleObject"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
START=f'<w:document xmlns:w="{W}" xmlns:m="{M}" xmlns:r="{R}" xmlns:o="{O}" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><w:body>'
OLE='<w:p><w:r><w:object><o:OLEObject ProgID="Equation.DSMT4" r:id="ole"/></w:object></w:r></w:p>'
OMML='<w:p><m:oMath><m:r><m:t>α</m:t></m:r></m:oMath></w:p>'


def relation(key,kind,target,external=False):
    mode=' TargetMode="External"' if external else ''
    return f'<Relationship Id="{key}" Type="{R}/{kind}" Target="{target}"{mode}/>'


def package(body=BASE, rels="",extra=None,content=CTYPES):
    parts={"[Content_Types].xml":content,"_rels/.rels":f'<Relationships xmlns="{PK}">'+
        relation("id1","officeDocument",MAIN)+'</Relationships>',
        MAIN:START+body+"</w:body></w:document>",MAINREL:f'<Relationships xmlns="{PK}">{rels}</Relationships>'}
    if extra:parts.update(extra)
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for name,value in parts.items():z.writestr(name,value)
    return buf.getvalue()


def edit(i=1,old="The results shows",new="The results show"):
    return dict(paragraph=i,before=old,after=new,reason="Correct agreement")


class WordTests(Local):
    def setUp(self):
        super().setUp()
        self.original=self.put("样本 a.docx",package())
        self.out=self.tmp/"新稿.docx"

    def apply(self,changes=None,output="新稿.docx",source=None):
        ref=Document.read(self.original)
        self.put("plan.json",dict(source_sha256=source or ref.sha,edits=[edit()] if changes is None else changes))
        args=SimpleNamespace(action="polish",plan="plan.json",output=output)
        return execute(self.tmp,[self.original],args)

    def test_preview(self):
        r=self.apply(output=None)
        self.assertFalse(self.out.exists())
        self.assertFalse(r["written"])
        self.assertTrue(r["protected_xml_equal"])

    def test_copy(self):
        raw=self.original.read_bytes()
        r=self.apply()
        self.assertEqual(self.original.read_bytes(),raw)
        self.assertEqual(r["changed_parts"],[MAIN])
        self.assertTrue(r["written"])
        self.assertEqual(Document.read(self.out).raw,Document(raw).raw.replace(b"results shows",b"results show"))

    def test_dry_suggestions(self):
        r=recommendations(Document.read(self.original))
        self.assertFalse(r["auto_applied"])
        self.assertIn("The results show",[i["after"].split(" that")[0] for i in r["suggestions"]])

    def test_multiple(self):
        r=self.apply([edit(1,"shows","show"),edit(1,"The results","These results")])
        self.assertTrue(r["written"],r["issues"])
        self.assertIn("These results show",Document.read(self.out).texts[0])

    def test_protect_added_quantity(self):
        r=self.apply([edit(),edit(1,"the level","the liquid level")])
        self.assertEqual(r["status"],"blocked")
        self.assertFalse(self.out.exists())

    def test_xml_escape(self):
        self.original.write_bytes(package(BASE.replace("the level","the level &amp; depth")))
        r=self.apply()
        self.assertIn(b"&amp;",Document.read(self.out).raw)
        self.assertTrue(r["written"])

    def test_original_cannot_be_overwritten(self):
        with self.assertRaises(ValueError):self.apply(output=self.original.name)

    def test_existing_copy(self):
        self.out.write_bytes(b"existing")
        with self.assertRaises(ValueError):self.apply()
        self.assertEqual(self.out.read_bytes(),b"existing")

    def test_escape(self):
        for where in ("../x.docx","abc\\x.docx","X:/a.docx","/a.docx","CON.docx","x.docm","abc.docx:ads","a /x.docx"):
            with self.subTest(where=where),self.assertRaises(ValueError):safe_destination(self.tmp,where)

    def test_bad_provenance(self):
        with self.assertRaises(ValueError):self.apply(source="f"*64)

    def test_invalid_plans(self):
        for e in [[],[edit(),edit()],[edit(True)],[edit(2)],[edit(1,"missing")],
                  [edit(1,"shows","shows")],[edit(1,"shows","")],[dict(edit(),reason=" ")]]:
            with self.subTest(e=e),self.assertRaises(ValueError):self.apply(changes=e)
        self.assertFalse(self.out.exists())

    def test_reject_invisible(self):
        for mark in ("\x00","\n","\u200f","\ufeff","\u2060","\u00ad","\u2029"):
            with self.subTest(mark=repr(mark)),self.assertRaises(ValueError):
                self.apply([edit(1,"shows","show"+mark)])

    def test_non_unique(self):
        self.original.write_bytes(package(BASE.replace("shows","shows shows")))
        with self.assertRaises(ValueError):self.apply([edit(1,"shows","show")])

    def test_stop_science(self):
        for a,b in [("5%","5"),("5%","6%"),("increased","decreased")]:
            r=self.apply([edit(1,a,b)])
            self.assertEqual(r["status"],"blocked")
            self.assertFalse(r["written"])
            self.assertFalse(self.out.exists())

    def test_moved_citation(self):
        a="Instability was observed [1]. Mixing was studied."
        b="Instability was observed. Mixing was studied [1]."
        self.original.write_bytes(package(f"<w:p><w:r><w:t>{a}</w:t></w:r></w:p>"))
        self.assertEqual(self.apply([edit(1,a,b)])["status"],"blocked")
        self.assertFalse(self.out.exists())

    def test_label_across_runs(self):
        self.original.write_bytes(package(BASE.replace("The results","The </w:t></w:r><w:r><w:t>results")))
        self.assertTrue(self.apply()["written"])

    def test_protected_regions(self):
        p=BASE[5:-6]
        for xml in ["<w:tbl><w:tr><w:tc>"+BASE+"</w:tc></w:tr></w:tbl>",
                    "<w:p>"+BEG+CODE+SEP+p+END+"</w:p>",
                    "<w:p><w:hyperlink>"+p+"</w:hyperlink></w:p>",
                    "<w:p><w:fldSimple w:instr='SEQ Fig.'>"+p+"</w:fldSimple></w:p>",
                    "<w:p><w:pPr><w:pStyle w:val='Caption'/></w:pPr>"+p+"</w:p>",
                    "<w:p><w:ins>"+p+"</w:ins></w:p>",
                    "<w:p><w:r><w:rPr><w:vertAlign w:val='superscript'/></w:rPr>"+p[5:]+"</w:p>",
                    "<w:sdt><w:sdtContent>"+BASE+"</w:sdtContent></w:sdt>",
                    BASE.replace("<w:r>","<w:r><w:rPr><w:i/></w:rPr>")]:
            self.original.write_bytes(package(xml))
            with self.subTest(xml=xml),self.assertRaises(ValueError):self.apply()
        self.assertFalse(self.out.exists())

    def test_cross_paragraph_field(self):
        data=package("<w:p>"+BEG+CODE+SEP+"</w:p>"+BASE+"<w:p>"+END+"</w:p>")
        self.assertIn(2,Document(data).locks)

    def test_ranges(self):
        for kind in ("commentRange","bookmark"):
            d=Document(package(f'<w:{kind}Start w:id="0"/>'+BASE+f'<w:{kind}End w:id="0"/>'))
            self.assertIn(1,d.locks)
            self.assertFalse(d.errors)

    def test_bibliography(self):
        doc=Document(package('<w:p><w:r><w:t>References</w:t></w:r></w:p>'+BASE))
        self.assertIn(2,doc.locks)

    def test_bibliography_heading_variants(self):
        para="<w:p><w:r><w:t>{}</w:t></w:r></w:p>"
        for heading in ("Works Cited","5) References","3、参考文献","Reference","Literature Cited","7. Bibliography"):
            with self.subTest(heading=heading):
                self.original.write_bytes(package(para.format("See [1].")+para.format(heading)+
                                                  para.format("[1] Smith. Fluid flow. 2000.")))
                doc=Document.read(self.original)
                self.assertEqual(inspect_word(doc)["citations"]["listed"],[1])
                self.assertIn(3,doc.locks)
                with self.assertRaises(ValueError):self.apply([edit(3,"Smith","Jones")])
                self.assertFalse(self.out.exists())

    def test_unstyled_caption(self):
        for caption in ("Fig. 1 Flow field","Figure 2(b) Velocity distribution","Table 1 Initial conditions",
                        "Fig. 9 oscillation frequency at different angles.","图 1 流场分布","表2 初始条件"):
            with self.subTest(caption=caption):
                self.assertIn(1,Document(package(f"<w:p><w:r><w:t>{caption}</w:t></w:r></w:p>")).locks)

    def test_figure_subject(self):
        for sentence in ("Figure 2 shows the flow.","Figure 4 further illustrates the field.",
                         "Figure 5 qualitatively demonstrates the patterns.","Figure 7 quantifies the volume.",
                         "Table 2 lists the parameters.","Fig. 1 compares results.","图 1 显示液面波动。"):
            with self.subTest(sentence=sentence):
                self.assertNotIn(1,Document(package(f"<w:p><w:r><w:t>{sentence}</w:t></w:r></w:p>")).locks)

    def test_reversed_bound_cannot_write(self):
        self.original.write_bytes(package(BASE.replace("increased by","increased by at least")))
        r=self.apply([edit(1,"at least","at most")])
        self.assertEqual(r["status"],"blocked")
        self.assertFalse(self.out.exists())

    def test_numeric_caption_style(self):
        doc=Document(package(BASE.replace("<w:p>",'<w:p><w:pPr><w:pStyle w:val="7"/></w:pPr>'),
            extra={"word/styles.xml":f'<w:styles xmlns:w="{W}"><w:style w:styleId="7"><w:name w:val="caption"/></w:style></w:styles>'}))
        self.assertIn(1,doc.locks)

    def test_unmatched_fields(self):
        for fields in (BEG+CODE,END,BEG+CODE+SEP+SEP+END,BEG+END,CODE):
            d=Document(package("<w:p>"+fields+"</w:p>"))
            self.assertTrue(d.errors)

    def test_nested_fields(self):
        d=Document(package("<w:p>"+BEG+CODE+BEG+CODE+END+SEP+END+"</w:p>"))
        self.assertEqual(d.inventory["complex_fields"],2)
        self.assertFalse(d.errors)

    def test_field_instruction_changed(self):
        base=BASE+"<w:p>"+BEG+CODE+SEP+END+"</w:p>"
        self.assertEqual(compare_docs(Document(package(base)),Document(package(base.replace("EN.CITE","REF a"))))["status"],"blocked")

    def test_external_field_only(self):
        d=Document(package(BASE+'<w:p><w:fldSimple w:instr="INCLUDETEXT example"/></w:p>'))
        self.assertTrue(d.no_write)

    def test_hyperlink_external(self):
        d=Document(package(BASE,relation("id","hyperlink","https://example.invalid",True)))
        self.assertEqual(d.external,1)
        self.assertFalse(d.errors)

    def test_external_image(self):
        d=Document(package(BASE,relation("id","image","https://example.invalid",True)))
        self.assertTrue(d.no_write)

    def test_header_reference(self):
        d=Document(package(BASE+'<w:sectPr><w:headerReference r:id="notfound"/></w:sectPr>'))
        self.assertTrue(d.errors)

    def test_missing_target(self):
        d=Document(package(BASE,relation("id","image","media/missing.png")))
        self.assertTrue(d.errors)

    def test_duplicate_target_ids(self):
        r=relation("id","hyperlink","https://example.invalid",True)
        self.assertTrue(Document(package(BASE,r+r)).errors)

    def test_missing_note_or_blip(self):
        for s in ["<a:blip/>",'<w:footnoteReference w:id="8"/>','<w:endnoteReference w:id="8"/>',
                  '<w:commentReference w:id="8"/>','<w:bookmarkStart w:id="7"/>']:
            self.assertTrue(Document(package(BASE+"<w:p><w:r>"+s+"</w:r></w:p>")).errors,s)

    def test_bad_ole(self):
        d=Document(package(OLE,relation("ole","oleObject","embeddings/a.bin"),{"word/embeddings/a.bin":b"empty"}))
        self.assertTrue(d.errors)

    def test_replaced_ole_same_count(self):
        def make(last):
            binary=bytes.fromhex("d0cf11e0a1b11ae1")+"Equation Native".encode("utf-16-le")+b"a"*512+last
            return Document(package(OLE,relation("ole","oleObject","embeddings/a.bin"),{"word/embeddings/a.bin":binary}))
        left,right=make(b"a"),make(b"b")
        self.assertEqual(left.inventory,right.inventory)
        self.assertFalse(left.errors)
        self.assertEqual(compare_docs(left,right)["status"],"blocked")

    def test_mathml(self):
        a=Document(package(OMML))
        b=Document(package(OMML.replace("α","β")))
        self.assertEqual(a.inventory["omml"],1)
        self.assertEqual(compare_docs(a,b)["status"],"blocked")

    def test_non_text_changes(self):
        for part in ("word/media/a.png","word/header1.xml","word/footer1.xml","word/comments.xml","word/footnotes.xml","customXml/item1.xml"):
            a,b=[Document(package(extra={part:s})) for s in ["<x/>","<y/>"]]
            self.assertEqual(compare_docs(a,b)["status"],"blocked")

    def test_style_move(self):
        fmt='<w:p><w:r><w:t>Pressure is </w:t></w:r><w:r><w:rPr><w:i/></w:rPr><w:t>p</w:t></w:r><w:r><w:t> here.</w:t></w:r></w:p>'
        other=fmt.replace("is ","is p").replace(">p<","> here<").replace("> here.<",">!<")
        self.assertEqual(compare_docs(Document(package(fmt)),Document(package(other)))["status"],"blocked")

    def test_macro_or_signature(self):
        for extra in ({"_xmlsignatures/sig1.xml":"<x/>"},{"word/vbaProject.bin":b"test"},
                      {"word/settings.xml":f'<w:settings xmlns:w="{W}"><w:documentProtection w:enforcement="1"/></w:settings>'}):
            d=Document(package(extra=extra))
            self.assertTrue(d.no_write)

    def test_no_doctype(self):
        with self.assertRaises(ValueError):Document(package(extra={"part.xml":"<!DOCTYPE a><a/>"}))

    def test_bad_path(self):
        # zipfile normalizes backslashes to slashes on Windows when writing.
        raw=package(extra={"x/w.xml":"<x/>"}).replace(b"x/w.xml",b"x\\w.xml")
        with self.assertRaises(ValueError):Document(raw)
        for path in ["../x.xml","/name.xml","WORD/document.xml"]:
            with self.subTest(name=path),self.assertRaises(ValueError):Document(package(extra={path:"<x/>"}))

    def test_cli_corrupted(self):
        p=self.put("bad.docx",b"broken")
        r=subprocess.run([sys.executable,"-IB","-X","utf8",str(SK/"scripts/rfcheck.py"),
                          "word","--root",str(self.tmp),p.name],capture_output=True,encoding="utf8",timeout=10)
        self.assertEqual((r.returncode,json.loads(r.stdout)["status"],r.stderr),(2,"invalid",""))

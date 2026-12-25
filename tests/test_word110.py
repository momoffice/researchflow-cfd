"""1.1.0 Word regression checks. Synthetic OPC archives, no desktop automation."""
import unittest
from types import SimpleNamespace
from xml.sax.saxutils import escape

from test_phase2 import Local
from test_word import package, edit, relation, BEG, SEP, END, CTYPES, W
from test_citations import cite
from rfcommon import doc_text
from rfdocx import Document, MAIN
from rfword import execute, inspect_word, compare_docs
from rfnumbers import compare

MC="http://schemas.openxmlformats.org/markup-compatibility/2006"
WPS="http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
PLAIN="The results shows a stable field."
MARK='<w:bookmarkStart w:id="10" w:name="_RefFig1"/>'
CLOSE='<w:bookmarkEnd w:id="10"/>'

def run(text):
    return '<w:r><w:t>'+escape(text)+'</w:t></w:r>'

def para(xml):
    return "<w:p>"+xml+"</w:p>"

def endnote():
    code=escape(cite((10,),"[1]"))
    return BEG+"<w:r><w:instrText>"+code+"</w:instrText></w:r>"+SEP+run("[1]")+END

def box(label,extra=""):
    caption=para(MARK+run("Figure ")+
                 '<w:fldSimple w:instr=" SEQ Figure \\* ARABIC ">'+run("1")+'</w:fldSimple>'+
                 run(". "+label)+CLOSE+endnote())
    return "<w:txbxContent>"+caption+extra+"</w:txbxContent>"

def choice(label,requires="shape",ns=""):
    return (f'<mc:Choice Requires="{requires}" {ns}><w:drawing><shape:txbx>'+
            box(label)+'</shape:txbx></w:drawing></mc:Choice>')

def alt(choices,backup=None,extra=""):
    fallback='' if backup is None else (
        '<mc:Fallback><w:pict><v:shape><v:textbox>'+box(backup,extra)+
        '</v:textbox></v:shape></w:pict></mc:Fallback>')
    return (f'<w:r><mc:AlternateContent xmlns:mc="{MC}" xmlns:shape="{WPS}" '
            'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:q="urn:unknown">'+
            choices+fallback+'</mc:AlternateContent></w:r>')


class Branches(Local):
    def check_projection(self,canvas,selected):
        data=package(para(canvas+run(PLAIN))+para(run("References"))+para(run("[1] Test.")))
        doc=Document(data)
        inventory=inspect_word(doc)
        self.assertEqual(inventory["issues"],[])
        self.assertEqual(inventory["citations"]["endnote_records"],1)
        self.assertEqual(inventory["equations"]["figures"]["numbers"],[1])
        self.assertEqual(inventory["equations"]["bookmarks"],["_RefFig1"])
        self.assertEqual(doc.inventory["complex_fields"],1)
        self.assertEqual(doc.texts,[PLAIN,"Figure 1. "+selected+"[1]","References","[1] Test."])
        self.assertEqual(doc_text(self.put("sample.docx",data)).splitlines(),doc.texts)
        self.assertEqual(doc.patch({}),doc.raw)
        self.assertEqual(len(doc.nodes),len(doc.offsets))

    def test_mirrored_caption_bookmark_seq_endnote(self):
        self.check_projection(alt(choice("Both"),"Both"),"Both")

    def test_single_branch_still_has_nested_paragraph(self):
        self.check_projection(alt(choice("Only")),"Only")

    def test_multiple_choices_first_supported_and_alias(self):
        self.check_projection(alt(choice("No","shape q")+choice("First","alias w",f'xmlns:alias="{WPS}"')+
                                  choice("Later"),"Backup"),"First")

    def test_scoped_rebinding_restores_outer_namespace(self):
        self.check_projection(alt(choice("No","shape",'xmlns:shape="urn:unknown"')+
                                  choice("Restored"),"Backup"),"Restored")

    def test_declared_unsupported_requires_fallback(self):
        self.check_projection(alt(choice("Skipped","custom3d",'xmlns:custom3d="urn:example:3d"'),
                                  "Backup"),"Backup")

    def test_undeclared_prefix_is_not_fallback(self):
        raw=package(para(alt(choice("Unknown","custom3d"),"Backup")))
        with self.assertRaises(ValueError):Document(raw)
        with self.assertRaises(ValueError):doc_text(self.put("a.docx",raw))

    def test_unsupported_with_no_fallback_keeps_other_text_and_locks(self):
        raw=package(para(alt(choice("No","q"))+run(PLAIN)))
        d=Document(raw)
        self.assertEqual(d.texts,[PLAIN])
        self.assertIn(1,d.locks)
        self.assertTrue(any("兼容" in m for m in d.notes+d.no_write))
        warnings=[]
        self.assertEqual(doc_text(self.put("a.docx",raw),warnings=warnings),PLAIN)
        self.assertTrue(warnings)

    def test_inactive_missing_relation(self):
        bad='<w:r><w:drawing><a:blip r:embed="missing"/></w:drawing></w:r>'
        d=Document(package(para(alt(choice("Live"),"Backup",bad)+run(PLAIN))))
        self.assertTrue(any("missing" in s for s in d.errors))

    def test_inactive_unclosed_bookmark(self):
        raw=package(para(alt(choice("Live"),"Backup",'<w:bookmarkStart w:id="4" w:name="missing"/>')))
        self.assertTrue(Document(raw).errors)

    def test_inactive_edit_breaks_skeleton(self):
        def sample(label):
            return Document(package(para(alt(choice("Live"),label)+run(PLAIN))))
        result=compare_docs(sample("Original"),sample("Other"))
        self.assertFalse(result["protected_xml_equal"])
        self.assertEqual(result["status"],"blocked")

    def test_two_real_bookmarks_still_conflict(self):
        b=para(MARK+run("here")+CLOSE)
        report=inspect_word(Document(package(b+b.replace('id="10"','id="11"'))))
        self.assertTrue(any("书签" in m for m in report["issues"]))


class Notes(Local):
    def make_doc(self,kind,value="2 Pa [2]."):
        part=f"word/{kind}s.xml"
        props=(f'<Override PartName="/{part}" ContentType="application/vnd.openxmlformats-officedocument.'
               f'wordprocessingml.{kind}s+xml"/>')
        xml=f'<w:{kind}s xmlns:w="{W}">'
        for j,style in enumerate(("separator","continuationSeparator","continuationNotice")):
            xml+=f'<w:{kind} w:id="{j-2}" w:type="{style}">'+para(run("ignored"))+f'</w:{kind}>'
        xml+=f'<w:{kind} w:id="1">'+para(run(value))+para(run(" "))+f'</w:{kind}></w:{kind}s>'
        body=para(run("4 Pa [1].")+f'<w:r><w:{kind}Reference w:id="1"/></w:r>')
        body+=para(run("References"))+para(run("[1] Test."))
        return package(body,relation("n",kind+"s",kind+"s.xml"),{part:xml},
                       CTYPES.replace("</Types>",props+"</Types>"))

    def test_real_notes_reported_and_excluded_from_text(self):
        for kind in ("footnote","endnote"):
            with self.subTest(kind=kind):
                a=self.make_doc(kind)
                doc=Document(a)
                result=inspect_word(doc)
                self.assertEqual(result["status"],"review")
                self.assertEqual(result["citations"]["cited"],[1])
                self.assertEqual(result["native_notes"],[dict(part=f"word/{kind}s.xml",side="input",count=1)])
                b=self.make_doc(kind,"10000 Pa")
                check=compare_docs(doc,Document(b))
                self.assertEqual(check["status"],"blocked")
                diff=compare(self.put("a.docx",a),self.put("b.docx",b))
                for r in (check,diff):
                    self.assertEqual([n["side"] for n in r["native_notes"]],["before","after"])
                self.assertEqual(diff["status"],"review")
                self.assertEqual(diff["removed"]+diff["added"],[])

    def test_empty_or_separator_only(self):
        for kind in ("footnote","endnote"):
            blank=self.make_doc(kind,"  ")
            result=inspect_word(Document(blank))
            self.assertEqual(result["status"],"ok")
            self.assertEqual(result["native_notes"],[])
            a=self.put("a.docx",blank)
            b=self.put("b.docx",self.make_doc(kind))
            self.assertEqual(compare(a,a)["native_notes"],[])
            self.assertEqual(compare(a,b)["native_notes"],[dict(side="after",part=f"word/{kind}s.xml",count=1)])


SUB='<w:r><w:rPr><w:vertAlign w:val="subscript"/></w:rPr><w:t>2</w:t></w:r>'
GO='<w:bookmarkStart w:id="0" w:name="_GoBack"/><w:bookmarkEnd w:id="0"/>'
COMMENT_START='<w:commentRangeStart w:id="8"/>'
COMMENT_END='<w:commentRangeEnd w:id="8"/>'
NEST=(BEG+'<w:r><w:instrText> IF </w:instrText></w:r>'+SEP+
      BEG+'<w:r><w:instrText> DATE </w:instrText></w:r>'+SEP+run("Today")+END+run("Outside")+END)


class LocalEditing(Local):
    def copy_edit(self,body,change=None):
        original=self.put("a.docx",package(body))
        d=Document.read(original)
        self.put("plan.json",dict(source_sha256=d.sha,edits=[change or edit()]))
        result=execute(self.tmp,[original],SimpleNamespace(action="polish",plan="plan.json",output="b.docx"))
        self.assertEqual(original.read_bytes(),d.blob)
        self.assertTrue(result["written"])
        self.assertTrue(result["protected_xml_equal"])
        self.assertEqual(result["changed_parts"],[MAIN])
        revised=Document.read(self.tmp/"b.docx")
        self.assertEqual(revised.raw,d.raw.replace(b"The results shows",b"The results show",1))
        self.assertEqual(revised.inventory,d.inventory)
        return d,revised

    def refuse(self,body,before,after):
        with self.assertRaises(ValueError):
            self.copy_edit(body,edit(1,before,after))
        self.assertFalse((self.tmp/"b.docx").exists())

    def test_same_paragraph_protected_runs(self):
        body=para(run(PLAIN)+GO+run("CO")+SUB+endnote()+MARK+run("safe")+CLOSE+
                  COMMENT_START+run("note")+COMMENT_END)
        d,b=self.copy_edit(body)
        self.assertEqual({n.text for n in d.editable},{PLAIN,"CO"})
        self.assertEqual(inspect_word(b)["citations"]["cited"],[1])

    def test_keep_existing_space_before_field_without_creating_more(self):
        body=para(run("The results shows flow ")+endnote())
        self.refuse(body,"flow ","flow  ")
        self.refuse(body,"flow ","flow")
        self.copy_edit(body)

    def test_unmarked_margin_cannot_be_added(self):
        self.refuse(para(run("plain text")),"text","text ")

    def test_before_textbox_no_offset_shift(self):
        self.copy_edit(para(alt(choice("Live"),"Backup")+run(PLAIN)))

    def test_nested_fields_protect_both_display_ranges(self):
        d,_=self.copy_edit(para(NEST+run(PLAIN)))
        self.assertEqual({n.text for n in d.editable},{PLAIN})
        self.assertEqual(d.inventory["complex_fields"],2)

    def test_closed_field_display_cannot_be_patched(self):
        body=para(run(PLAIN)+endnote())
        self.refuse(body,"[1]","[2]")
        a=Document(package(body))
        b=Document(package(body.replace(">[1]<",">[2]<")))
        self.assertNotEqual(a.skeleton,b.skeleton)
        self.assertFalse(compare_docs(a,b)["protected_xml_equal"])

    def test_range_or_special_run_cannot_be_patched(self):
        for s,x,y in [(MARK+run("safe")+CLOSE,"safe","unsafe"),
                      (COMMENT_START+run("safe")+COMMENT_END,"safe","unsafe"),
                      (SUB,"2","1"),(NEST,"Outside","Inside"),(NEST,"Today","Yesterday"),
                      ('<w:hyperlink>'+run("safe")+'</w:hyperlink>',"safe","unsafe"),
                      ('<w:fldSimple w:instr=" DATE ">'+run("safe")+'</w:fldSimple>',"safe","unsafe")]:
            with self.subTest(xml=s):
                body=para(run(PLAIN)+s)
                self.refuse(body,x,y)
                d=Document(package(body))
                self.assertEqual({n.text for n in d.editable},{PLAIN})

    def test_no_insertion_at_protected_boundary(self):
        for fragment in (endnote(),MARK+run("caption")+CLOSE,SUB,GO):
            with self.subTest(xml=fragment):
                self.refuse(para(run("word")+fragment),"word","words")

    def test_unclosed_and_crossing_ranges_are_not_editable(self):
        for fragment in (BEG,MARK,COMMENT_START,MARK+COMMENT_START+run("x")+CLOSE+COMMENT_END):
            with self.subTest(xml=fragment):
                self.refuse(para(run(PLAIN)+fragment),"shows","show")

    def test_cross_paragraph_locks_both_ends(self):
        for x,y in [(BEG+'<w:r><w:instrText> DATE </w:instrText></w:r>'+SEP,END),
                    (MARK,CLOSE),(COMMENT_START,COMMENT_END)]:
            d=Document(package(para(run(PLAIN)+x)+para(run("continued"))+para(y+run(PLAIN))))
            self.assertEqual(set(d.locks),{1,2,3})

    def test_unselected_broken_relation_rejects_write(self):
        bad='<w:r><w:drawing><a:blip r:embed="missing"/></w:drawing></w:r>'
        self.refuse(para(alt(choice("Live"),"Backup",bad)+run(PLAIN)),"shows","show")

    def test_simple_inline_math_remains_locked(self):
        d,_=self.copy_edit(para(run(PLAIN)+'<m:oMath><m:r><m:t>z</m:t></m:r></m:oMath>'))
        self.assertEqual({n.text for n in d.editable},{PLAIN})

    def test_no_ordinary_node_inside_textbox(self):
        raw=package(para(alt(choice("Live"),"Backup")+run(PLAIN)))
        d=Document(raw)
        self.assertIn(2,d.locks)
        self.assertEqual({n.text for n in d.editable},{PLAIN})

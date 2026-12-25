"""ResearchFlow CFD local checks and plan-based DOCX copy editing. Run with python -IB -X utf8 rfcheck.py --help."""
import argparse
import csv
import json
from pathlib import Path
import sys
from xml.etree.ElementTree import ParseError
import zipfile
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parent))


def run(args):
    from rfcommon import regular_file, require
    if args.action=="doctor":
        from rfdoctor import doctor
        return doctor()
    root=args.root.resolve(strict=True)
    require(root.is_dir(),"需指定项目目录")
    paths=[regular_file(root,item) for item in args.file]
    if args.action in ("word","polish"):
        from rfword import execute
        return execute(root,paths,args)
    if args.action=="design":
        from rfdesign import design
        return design(paths[0],args.response,args.levels,ignore=args.ignore,vacant=args.vacant)
    if args.action=="refs":
        from rfrefs import audit
        return audit(paths)
    if args.action=="diff":
        from rfnumbers import compare
        return compare(*paths)
    if args.action in ("journal","plan","review"):
        from rfgates import journal, plan, review
        if args.action=="journal":return journal(paths[0])
        if args.action=="plan":return plan(paths[0])
        return review(root,paths[0])
    if args.action=="figure":
        from rffigure import figure
        return figure(root,paths[0],args.purpose)
    if args.action in ("grid","timestep","fft"):
        from rfanalysis import run_analysis
        return run_analysis(root,paths[0],args)
    raise ValueError("未知命令")


def parse_args():
    from rfanalysis import register
    cli=argparse.ArgumentParser(description=__doc__)
    commands=cli.add_subparsers(dest="action",required=True)
    commands.add_parser("doctor",help="检测当前解释器和技能内部引用")
    for name,n,info in [("refs","+","检查 RIS、BibTeX、CSV、JSON 及重复候选"),
                        ("design",1,"核对正交表的编号、水平、组合与极差"),
                        ("diff",2,"比较 TXT、MD、DOCX 或指标 CSV"),
                        ("journal",1,"检查期刊台账 CSV"),
                        ("review",1,"核对审稿意见与原文"),
                        ("plan",1,"检查采集声明"),
                        ("figure",1,"比对 Origin 工程的分组数据回读记录")]:
        sub=commands.add_parser(name,help=info)
        sub.add_argument("--root",required=True,type=Path)
        sub.add_argument("file",nargs=n,help="相对于项目根目录的文件名")
        if name=="design":
            sub.add_argument("--response",required=True,help="本次分析的响应列")
            sub.add_argument("--ignore",action="append",help="排除其余响应等非因子列，逗号分隔")
            sub.add_argument("--vacant",action="append",help="指定有水平编码的误差空列，逗号分隔")
            sub.add_argument("--levels",type=int,required=True,help="各因子应有的共同水平数")
        if name=="figure":sub.add_argument("--purpose",required=True,choices=["exercise","research"])
    for mode,description in (("word","核对 DOCX 结构、公式、引文，或对照两份文稿"),
                             ("polish","提出英语修改建议、试核定位计划或另存受保护副本")):
        sub=commands.add_parser(mode,help=description,description=description)
        sub.add_argument("--root",type=Path,required=True)
        sub.add_argument("file",nargs="+" if mode=="word" else 1)
        if mode=="word":
            sub.add_argument("--renders",nargs=2,metavar=("BEFORE_PDF","AFTER_PDF"),
                             help="同一环境从两份 DOCX 分别导出的 PDF")
        if mode=="polish":
            sub.add_argument("--plan",help="修改计划 JSON，相对项目路径")
            sub.add_argument("--output",help="全新 DOCX 相对路径。不提供时绝不写文件")
    register(commands)
    return cli.parse_args()


def main():
    # Keep even startup diagnostics off the CSV stream if the package is incomplete.
    export=any(s in ("--format=csv","--format=welch-csv") or
               s=="--format" and sys.argv[i+1:i+2] in (["csv"],["welch-csv"])
               for i,s in enumerate(sys.argv))
    try:
        args=parse_args()
        export=getattr(args,"format",None) in ("csv","welch-csv")
        result=run(args)
        code=0 if result["status"]=="ok" else 1
        if export and result["status"]!="blocked":
            from rfanalysis import origin_table
            view=origin_table(result,args.format)
            if result["warnings"]:
                print(json.dumps(result["warnings"],ensure_ascii=False),file=sys.stderr)
            print(view,end="")
            return code
    except (ImportError,SyntaxError,ValueError,OSError,LookupError,
            csv.Error,zipfile.BadZipFile,zlib.error,ArithmeticError,RuntimeError) as exc:
        if isinstance(exc,(LookupError,ParseError,UnicodeError,zipfile.BadZipFile,zlib.error)):
            reason="文件编码、压缩内容或文档结构无效，请核对原始文件"
        elif isinstance(exc,(ImportError,SyntaxError)):
            reason="技能模块缺失或无法加载，请核对安装包与运行环境"
        else:
            reason=str(exc)
        result={"status":"invalid","reason":reason,"scientific_review":"not_performed"}
        code=2
    print(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2),file=sys.stderr if export else sys.stdout)
    return code

if __name__=="__main__":
    raise SystemExit(main())

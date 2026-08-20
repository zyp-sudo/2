from pathlib import Path

p = Path(r"D:\2\talentmatch-frontend\src\PlatformPages.tsx")
text = p.read_text(encoding="utf-8")
old = (
    'type GraphNode={id:string;label:string;type:"person"|"skill"|"gap"|"job";score:number;x:number;y:number;desc:string};\n'
    "type JobFit={score:number;summary:string;matched:string[];gaps:string[];path:string[]};"
)
new = (
    'type GraphNode={id:string;label:string;type:"person"|"skill"|"gap"|"job";score:number;x:number;y:number;desc:string;jobId?:string};\n'
    "type JobFit=GraphJobFit;"
)
if old not in text:
    idx = text.find("type GraphNode=")
    print("OLD NOT FOUND")
    print(repr(text[idx:idx + 260]))
else:
    p.write_text(text.replace(old, new, 1), encoding="utf-8")
    print("OK")

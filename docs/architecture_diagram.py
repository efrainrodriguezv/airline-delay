"""Draws docs/architecture.png (run: python docs/architecture_diagram.py). Needs matplotlib."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Patch
plt.rcParams["font.family"]="DejaVu Sans"; plt.rcParams["text.parse_math"]=False

SRC=("#F2F2EF","#8A8A85"); STORE=("#E6EEF7","#4A6E9A"); TOOL=("#FBE9DC","#C2571A")
W,H=2.2,1.25
fig,ax=plt.subplots(figsize=(16.5,7.2),dpi=200); ax.set_xlim(-0.2,14.4); ax.set_ylim(-0.6,7.3); ax.axis("off")

def box(x,y,title,sub,style,w=W,h=H):
    f,e=style
    ax.add_patch(FancyBboxPatch((x-w/2,y-h/2),w,h,boxstyle="round,pad=0.02,rounding_size=0.12",fc=f,ec=e,lw=1.8))
    ax.text(x,y+h*0.2,title,ha="center",va="center",fontsize=12.5,weight="bold",color="#222")
    ax.text(x,y-h*0.17,sub,ha="center",va="center",fontsize=9,color="#444",linespacing=1.3)
def arrow(p,q,label=None,off=(0,0.22),rad=0):
    ax.annotate("",xy=q,xytext=p,arrowprops=dict(arrowstyle="-|>",lw=1.6,color="#555",mutation_scale=16,connectionstyle=f"arc3,rad={rad}"))
    if label: ax.text((p[0]+q[0])/2+off[0],(p[1]+q[1])/2+off[1],label,ha="center",va="center",fontsize=8.8,color="#555",style="italic")

ax.text(0,7.0,"FlightWise: airline delay propagation pipeline",fontsize=17,weight="bold",color="#222")
ax.text(0,6.55,"149.7M flight legs, 2003–2025.  Ingest → transform → query → serve → ask",fontsize=11,color="#555")

y1,y2=4.3,1.2
xs=[1.1,4.1,7.1,10.1,13.1]
box(xs[0],y1,"BTS On-Time","276 monthly zips\n2003–2025",SRC)
box(xs[1],y1,"Cloud Storage","raw CSV.gz\n65 GB uncompressed",STORE)
box(xs[2],y1,"Spark","Dataproc Serverless\ncast, rotation window",TOOL)
box(xs[3],y1,"Curated Parquet","by Year/Month: flights\n1.69 GiB, rotation 2.63 GiB",STORE)
box(xs[4],y1,"DuckDB","EDA, cost mapper,\nask-it-twice checks",TOOL)
box(xs[4],y1+1.75,"A4A delay cost","$/block minute\n(DOT Form 41)",SRC,h=1.0)

box(xs[1],y2,"Claude","analyst Q&A,\nanswers checked vs DuckDB",TOOL)
box(xs[2],y2,"MongoDB MCP","server",TOOL)
box(xs[3],y2,"MongoDB Atlas","serving docs +\nAtlas Search on filings",TOOL,w=2.4)
box(xs[4]+0.1,y2,"SEC EDGAR","10-K text, 11 carriers\n4,363 passages",SRC)

for a,b,l in [(0,1,"stream"),(1,2,"read"),(2,3,"write"),(3,4,"scan")]:
    arrow((xs[a]+W/2,y1),(xs[b]-W/2,y1),l,off=(0,0.38) if "\n" in l else (0,0.22))
arrow((xs[4],y1+1.75-0.5),(xs[4],y1+H/2))
arrow((xs[4]-0.4,y1-H/2),(xs[3]+0.5,y2+H/2),"serving JSONL",off=(-0.8,0.05))
arrow((xs[4]+0.1-W/2,y2),(xs[3]+1.2,y2))
arrow((xs[3]-1.2,y2),(xs[2]+W/2,y2),"MQL")
arrow((xs[2]-W/2,y2),(xs[1]+W/2,y2),"tools")

ax.legend(handles=[Patch(fc=TOOL[0],ec=TOOL[1],label="Class tool (counts toward the three)"),
                   Patch(fc=STORE[0],ec=STORE[1],label="Storage"),
                   Patch(fc=SRC[0],ec=SRC[1],label="Public data source")],
          loc="lower left",bbox_to_anchor=(0.0,-0.02),ncol=3,frameon=False,fontsize=10)
fig.savefig(__import__("pathlib").Path(__file__).with_name("architecture.png"),bbox_inches="tight",facecolor="white")

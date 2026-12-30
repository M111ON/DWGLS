const fs=require("fs"),vm=require("vm");
const html=fs.readFileSync(process.argv[2],"utf8");
const js=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const noop=()=>{};
const ctx2d=new Proxy({}, {get:()=>noop,set:()=>true});
const mk=()=>({value:"0.2",checked:true,style:{},textContent:"",innerHTML:"",append:noop,getContext:()=>ctx2d,setPointerCapture:noop});
const els={};
const sandbox={document:{getElementById:id=>els[id]??=mk(),createElement:()=>mk()},
 matchMedia:()=>({matches:false}),requestAnimationFrame:noop,Math,console};
vm.createContext(sandbox);
vm.runInContext(js,sandbox);
const run=s=>vm.runInContext(s,sandbox);

// 1) โครงสร้างหน้า
console.log("T faces:",run("T.length"),"| inner:",run("T.filter(t=>t.inn).length"),"| outer:",run("T.filter(t=>!t.inn).length"),"| EG:",run("EG.length"));
console.log("CARD table (li->rank):",JSON.stringify(run("CARD")),"| distinct:",run("new Set(CARD).size"),"| max:",run("Math.max(...CARD)"));
// capo ต่อ mini = 1 และขอบวงจรเป็นขอบ Q3 จริง
console.log("capo per mini:",JSON.stringify(run("(()=>{const c=Array(8).fill(0);EG.forEach(([a,b],l)=>{if(CARD[l]>8){c[a]++;c[b]++}});return c})()")));
console.log("cycle edges all bit-adjacent:",run("EG.every(([a,b])=>{const x=a^b;return x&&!(x&(x-1))})"));

// 2) ตรวจขอบเขต ทุกโหมด ทุก inMode
const ns=[1,2,3,4,6,8,12,16,24,32];
for(const im of ["rnd","cyc"]){
  run(`inMode="${im}"`);
  console.log("\n== inner mode:",im,"==");
  for(const m of ["row","chain"]){
    for(const n of ns){
      const r=run(`audit(${n},"${m}")`);
      const pass=r.ok===r.tot&&r.tot===r.exp&&r.card===r.cubes&&r.out===r.cubes&&(m!=="row"||r.rows===r.rowsExp);
      console.log(`${m.padEnd(5)} n=${String(n).padStart(2)} cubes=${String(r.cubes).padStart(5)} joints ${r.ok}/${r.tot} (exp ${r.exp}) cards ${r.card} outer ${r.out} rows ${r.rows}/${r.rowsExp}  ${pass?"PASS":"--"}`);
    }
  }
}
// 3) การสุ่ม 200 ก้อนซ้ำ: ตัวเหลือ (สำรอง) derive ได้เสมอและ = ใบที่ไม่อยู่
run('inMode="rnd"');
console.log("\nspare derive (2000 random cubes):",run(`(()=>{let ok=0;for(let i=0;i<2000;i++){const L=[];setInner(L);const c={L};const s=spare(c);ok+=(s>=1&&s<=13&&!L.slice(0,12).includes(s))}return ok})()`));
console.log("cyc spare always 13:",run(`(()=>{inMode="cyc";const L=[];setInner(L);const r=spare({L});inMode="rnd";return r})()`));
// 4) ปุ่ม/โหมดอื่น: slide, reshuffle, undo ไม่ error
run(`mode="row";reset();slide(0,1);slide(1,1);slide(2,1);reshuffle();cubes.pop();`);
console.log("slide/reshuffle/undo ok; cubes=",run("cubes.length"));
// 5) วาดจริงด้วย stub: ไม่ error ทั้ง lod และไม่ lod
run(`dirty=1;requestAnimationFrame=()=>{};`);
for(const n of [2,16]){run(`mode="row";fill(${n});dirty=1;draw()`);console.log("draw n="+n+" ok, status:",els.st.textContent)}

// 6) case ผสมกัน: สัดส่วนตัวใหญ่ของหน้าปลายเส้น แยกตามทิศ + ทุกข้อต่อเป็นใหญ่ 1 เล็ก 1
run(`mode="row";inMode="rnd";fill(6)`);
console.log("\nupper share per face dir (outer, n=6):",JSON.stringify(run(`(()=>{const a=Array(6).fill(0),n=Array(6).fill(0);cubes.forEach(c=>{T.forEach((t,i)=>{if(t.inn)return;const x=ch(c,i);a[t.f]+=(x===x.toUpperCase());n[t.f]++})});return a.map((v,i)=>+(v/n[i]).toFixed(2))})()`)));
console.log("frame upper share per dir:",JSON.stringify(run(`(()=>{const a=Array(6).fill(0);cubes.forEach(c=>{for(let f=0;f<6;f++){const x=chS(c,f);a[f]+=(x===x.toUpperCase())}});return a.map(v=>+(v/cubes.length).toFixed(2))})()`)));
const r6=run(`audit(6,"row")`);console.log("n=6 joints",r6.ok+"/"+r6.tot);
console.log("case info bits stored: 0 (derived from char code)");

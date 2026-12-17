// Presentation primitives only. Coordinates are millimetres from the top edge,
// with measured text heights and page breaks before grouped blocks.
export const PDF_COLORS={
 red:[128,27,36],ink:[27,43,61],muted:[83,96,108],rule:[222,226,230],
 pale:[250,244,245],panel:[246,248,250],white:[255,255,255],
 green:[53,133,103],yellow:[210,162,60],negative:[189,80,88]
};
export const cleanPdfText=value=>String(value??'').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,'').trim();
export function formatPdfRange(range,locale){
 const format=new Intl.DateTimeFormat(locale,{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
 const date=value=>format.format(new Date(value+'T12:00:00Z'));
 return date(range.start)+' – '+date(range.end);
}
export class CandidatePdfLayout{
 constructor(pdf,{title,range,periodLabel,generatedLabel,generated}){
  this.pdf=pdf;this.title=title;this.range=range;this.margin=15;this.width=180;this.right=195;this.bottom=265;this.pageTop=27;
  this.box(0,0,210,35,PDF_COLORS.red,0);
  this.line('BAWASLU',15,6,{size:18,bold:true,color:PDF_COLORS.white});
  this.line(title,15,17,{size:13,bold:true,color:PDF_COLORS.white});
  this.y=41;
  this.line(periodLabel,15,this.y,{size:9,bold:true,color:PDF_COLORS.muted});
  this.line(range,15,this.y+5,{size:15,bold:true});
  // Generation date is intentionally separate from the actual reporting dates.
  this.line(generatedLabel+' '+generated,195,this.y+6,{size:8.5,align:'right',color:PDF_COLORS.muted});
  this.y+=19;
 }
 font({size=11,bold=false,color=PDF_COLORS.ink}={}){
  this.pdf.setFont('helvetica',bold?'bold':'normal');this.pdf.setFontSize(size);this.pdf.setTextColor(...color);
 }
 line(text,x,y,{size=11,bold=false,color=PDF_COLORS.ink,align='left'}={}){
  this.font({size,bold,color});this.pdf.text(cleanPdfText(text),x,y+size*.3528*.82,{align});
 }
 lines(text,width,{size=11,bold=false}={}){
  this.font({size,bold});return this.pdf.splitTextToSize(cleanPdfText(text)||'—',width);
 }
 measure(text,width=this.width,opts={}){
  const line=opts.leading||((opts.size||11)*.3528*1.43);
  return this.lines(text,width,opts).length*line;
 }
 box(x,y,w,h,color,radius=2,border=null){
  this.pdf.setFillColor(...color);if(border){this.pdf.setDrawColor(...border);this.pdf.setLineWidth(.2)}
  if(radius)this.pdf.roundedRect(x,y,w,h,radius,radius,border?'FD':'F');
  else this.pdf.rect(x,y,w,h,border?'FD':'F');
 }
 rule(y,x=this.margin,right=this.right){
  this.pdf.setDrawColor(...PDF_COLORS.rule);this.pdf.setLineWidth(.2);this.pdf.line(x,y,right,y);
 }
 newPage(){
  this.pdf.addPage();this.box(0,0,210,17,PDF_COLORS.red,0);
  this.line('BAWASLU  |  '+this.title,15,5,{size:10,bold:true,color:PDF_COLORS.white});
  this.line(this.range,195,5,{size:9,align:'right',color:PDF_COLORS.white});
  this.y=this.pageTop;
  if(this.continuation){this.line(this.continuation,this.margin,this.y,{size:9,bold:true,color:PDF_COLORS.muted});this.y+=7}
 }
 reserve(height){
  if(this.y+height>this.bottom&&this.y>this.pageTop)this.newPage();
 }
 gap(mm=3){this.y+=mm}
 write(text,{size=11,bold=false,color=PDF_COLORS.ink,leading=size*.3528*1.43,after=3,indent=0,width=this.width-indent}={}){
  const lines=this.lines(text,width,{size,bold});
  for(const line of lines){this.reserve(leading);this.line(line,this.margin+indent,this.y,{size,bold,color});this.y+=leading}
  this.y+=after;
 }
 section(title,follow=12){
  this.reserve(15+follow);
  this.box(this.margin,this.y,1.6,7,PDF_COLORS.red,0);
  this.line(title,this.margin+5,this.y,{size:14,bold:true});
  this.y+=10;this.rule(this.y);this.y+=5;
 }
 labelled(label,value,{size=11}={}){
  if(!cleanPdfText(value))return;
  this.reserve(13);
  this.write(label,{size:9,bold:true,color:PDF_COLORS.muted,after:1});
  this.write(value,{size,after:4});
 }
 // Two-column cards keep comparable information side by side. Oversized
 // content falls back to flowing full-width blocks rather than clipping.
 pairHeight(items){
  const cards=items.filter(([,value])=>cleanPdfText(value));
  if(!cards.length)return 0;
  const inner=(this.width-5)/2-8;
  return Math.max(...cards.map(([label,value])=>this.measure(label,inner,{size:9,bold:true})+this.measure(value,inner,{size:10.5})))+11;
 }
 pair(items){
  const cards=items.filter(([,value])=>cleanPdfText(value));
  if(!cards.length)return;
  if(cards.length!==2){for(const [label,value] of cards)this.labelled(label,value);return}
  const height=this.pairHeight(cards),w=(this.width-5)/2;
  if(height>this.bottom-this.pageTop){for(const [label,value] of cards)this.labelled(label,value);return}
  this.reserve(height+3);
  cards.forEach(([label,value],i)=>{
   const x=this.margin+i*(w+5),top=this.y;
   this.box(x,top,w,height,PDF_COLORS.panel,2,PDF_COLORS.rule);
   let cursor=top+4;
   for(const line of this.lines(label,w-8,{size:9,bold:true})){this.line(line,x+4,cursor,{size:9,bold:true,color:PDF_COLORS.muted});cursor+=4.54}
   cursor+=1.5;
   for(const line of this.lines(value,w-8,{size:10.5})){this.line(line,x+4,cursor,{size:10.5});cursor+=5.3}
  });
  this.y+=height+4;
 }
 titleBand(title){
  const h=this.measure(title,this.width-10,{size:13,bold:true})+8;
  if(h>this.bottom-this.pageTop){this.write(title,{size:13,bold:true,color:PDF_COLORS.red});return}
  this.reserve(h+16);
  this.box(this.margin,this.y,this.width,h,PDF_COLORS.pale,2);
  let y=this.y+4;
  for(const line of this.lines(title,this.width-10,{size:13,bold:true})){this.line(line,this.margin+5,y,{size:13,bold:true,color:PDF_COLORS.red});y+=13*.3528*1.43}
  this.y+=h+5;
 }
 finish(){
  const pages=this.pdf.getNumberOfPages();
  for(let i=1;i<=pages;i++){
   this.pdf.setPage(i);this.rule(274);
   this.line('BAWASLU  |  '+this.title,15,278,{size:8,color:PDF_COLORS.muted});
   this.line(i+' / '+pages,195,278,{size:8,align:'right',color:PDF_COLORS.muted});
  }
 }
}

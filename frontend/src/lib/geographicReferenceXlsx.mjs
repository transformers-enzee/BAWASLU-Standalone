// Small dependency-free OOXML export for authorized draft geographic metadata.
import {REFERENCE_COLUMNS} from './referenceReviewCsv.mjs';
const encoder=new TextEncoder();
const ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const rel='http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const pkg='http://schemas.openxmlformats.org/package/2006/relationships';
const declaration='<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
function xml(value){
 const s=String(value??'');
 if(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\uFFFE\uFFFF]/u.test(s))throw Error('Invalid XML text');
 return s.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&apos;");
}
function crc32(bytes){
 let crc=0xffffffff;
 for(const b of bytes){crc^=b;for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}
 return (crc^0xffffffff)>>>0;
}
function bytes(length){const array=new Uint8Array(length);return {array,view:new DataView(array.buffer)};}
function zip(files){
 const chunks=[],central=[];let offset=0,centralSize=0;
 for(const [name,text] of Object.entries(files)){
  const filename=encoder.encode(name),data=encoder.encode(declaration+text),crc=crc32(data);
  const local=bytes(30),c=bytes(46);
  local.view.setUint32(0,0x04034b50,true);local.view.setUint16(4,20,true);
  local.view.setUint16(12,33,true);local.view.setUint32(14,crc,true);local.view.setUint32(18,data.length,true);local.view.setUint32(22,data.length,true);local.view.setUint16(26,filename.length,true);
  c.view.setUint32(0,0x02014b50,true);c.view.setUint16(4,20,true);c.view.setUint16(6,20,true);
  c.view.setUint16(14,33,true);c.view.setUint32(16,crc,true);c.view.setUint32(20,data.length,true);c.view.setUint32(24,data.length,true);c.view.setUint16(28,filename.length,true);c.view.setUint32(42,offset,true);
  chunks.push(local.array,filename,data);central.push(c.array,filename);offset+=30+filename.length+data.length;centralSize+=46+filename.length;
 }
 const e=bytes(22),count=Object.keys(files).length;
 e.view.setUint32(0,0x06054b50,true);e.view.setUint16(8,count,true);e.view.setUint16(10,count,true);e.view.setUint32(12,centralSize,true);e.view.setUint32(16,offset,true);
 const out=new Uint8Array(offset+centralSize+22);let pos=0;
 for(const part of [...chunks,...central,e.array]){out.set(part,pos);pos+=part.length;}
 return out;
}
export function geographicReferenceXlsx(rows){
 if(!Array.isArray(rows)||rows.length===0||rows.length>600||rows.some(r=>!r||typeof r.id!=='string'||!/^\d{2}(?:\.\d{2})?$/.test(r.id)))throw Error('Invalid geographic reference directory');
 const all=[REFERENCE_COLUMNS,...rows.map(r=>REFERENCE_COLUMNS.map(k=>r[k]))];
 // Every cell is explicitly an inline string, including formula-looking text.
 // No formulas, external links, macros, or spreadsheet numeric coercion.
 const sheet=all.map((row,i)=>'<row r="'+(i+1)+'">'+row.map((v,j)=>'<c r="'+String.fromCharCode(65+j)+(i+1)+'" t="inlineStr"><is><t xml:space="preserve">'+xml(v)+'</t></is></c>').join('')+'</row>').join('');
 return zip({
 '[Content_Types].xml':'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
 '_rels/.rels':'<Relationships xmlns="'+pkg+'"><Relationship Id="rId1" Type="'+rel+'/officeDocument" Target="xl/workbook.xml"/></Relationships>',
 'xl/workbook.xml':'<workbook xmlns="'+ns+'" xmlns:r="'+rel+'"><sheets><sheet name="Draft geography" sheetId="1" r:id="rId1"/></sheets></workbook>',
 'xl/_rels/workbook.xml.rels':'<Relationships xmlns="'+pkg+'"><Relationship Id="rId1" Type="'+rel+'/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
 'xl/worksheets/sheet1.xml':'<worksheet xmlns="'+ns+'"><sheetData>'+sheet+'</sheetData></worksheet>'
 });
}
export function downloadGeographicReferenceXlsx(rows){
 const url=URL.createObjectURL(new Blob([geographicReferenceXlsx(rows)],{type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}));
 const a=document.createElement('a');a.href=url;a.download='BAWASLU-draft-R02.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}

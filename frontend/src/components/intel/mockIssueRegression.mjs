// Fixed fictional classroom exercise, not an electoral registry or live classifier.
const fixtures=[
 {id:'F01',text:'The imaginary board notice states that the fictional service opens at 08:00. The exercise rule specifies 09:00.',expected:{status:'POTENTIAL',types:['MOCK_TIME']}},
 {id:'F02',text:'The imaginary notice lists 09:00 and includes the required access instructions.',expected:{status:'NO_INDICATION',types:[]}},
 {id:'F03',text:'The imaginary notice gives no opening time; its access instructions are complete.',expected:{status:'UNDETERMINED',types:[]}},
 {id:'F04',text:'The imaginary notice lists 08:00 instead of 09:00 and explicitly says the required access instructions are omitted.',expected:{status:'POTENTIAL',types:['MOCK_TIME','MOCK_ACCESS']}},
 {id:'F05',text:'The imaginary notice lists 09:00 and explicitly says the required access instructions are omitted.',expected:{status:'POTENTIAL',types:['MOCK_ACCESS']}},
 {id:'F06',text:'The imaginary notice contains a draft time of 08:00, explicitly superseded by the final time of 09:00; access instructions are complete.',expected:{status:'NO_INDICATION',types:[]}},
 {id:'F07',text:'Two imaginary versions give conflicting opening times; neither is marked final. Access instructions are complete.',expected:{status:'UNDETERMINED',types:[]}},
 {id:'F08',text:'The imaginary exercise explicitly states a required receipt was omitted; the time and access rules are satisfied. No named mock category covers receipts.',expected:{status:'POTENTIAL',types:['MOCK_OTHER']}}
];
const prepared=[
 {status:'POTENTIAL',types:['MOCK_TIME']},
 {status:'POTENTIAL',types:['MOCK_ACCESS']},
 {status:'NO_INDICATION',types:[]},
 {status:'POTENTIAL',types:['MOCK_TIME']},
 {status:'POTENTIAL',types:['MOCK_ACCESS']},
 {status:'NO_INDICATION',types:[]},
 {status:'UNDETERMINED',types:[]},
 {status:'POTENTIAL',types:['MOCK_OTHER']}
];
const statuses=new Set(['POTENTIAL','NO_INDICATION','UNDETERMINED']);
const types=new Set(['MOCK_TIME','MOCK_ACCESS','MOCK_OTHER']);
function valid(a){
 return !!a && statuses.has(a.status) && Array.isArray(a.types) && a.types.every(t=>types.has(t)) && new Set(a.types).size===a.types.length && (a.status==='POTENTIAL'?a.types.length>0:a.types.length===0);
}
function score(answers){
 if(answers.length!==fixtures.length)throw Error('Fixture count mismatch');
 let statusCorrect=0,exactCorrect=0,tp=0,fp=0,fn=0,invalid=0,uncertainCorrect=0;
 const rows=fixtures.map((f,i)=>{
  const a=answers[i],ok=valid(a),expected=f.expected;
  if(!ok)invalid++;
  const actual=new Set(ok?a.types:[]),target=new Set(expected.types);
  const statusMatch=ok&&a.status===expected.status;
  const exact=statusMatch&&actual.size===target.size&&[...target].every(t=>actual.has(t));
  statusCorrect+=Number(statusMatch);exactCorrect+=Number(exact);
  if(expected.status==='UNDETERMINED'&&statusMatch)uncertainCorrect++;
  for(const t of actual)target.has(t)?tp++:fp++;
  for(const t of target)if(!actual.has(t))fn++;
  return {id:f.id,text:f.text,expected:{...expected,types:[...expected.types]},answer:ok?{...a,types:[...a.types]}:null,statusMatch,exact};
 });
 return {count:fixtures.length,statusCorrect,exactCorrect,tp,fp,fn,invalid,uncertainCorrect,uncertainTotal:fixtures.filter(f=>f.expected.status==='UNDETERMINED').length,precision:tp+fp?tp/(tp+fp):null,recall:tp+fn?tp/(tp+fn):null,rows};
}
export function mockIssueRegression(){
 const reference=fixtures.map(f=>f.expected);
 const altered=prepared.map(a=>({...a,types:[...a.types]}));
 return {basis:'PREPARED_FICTIONAL_SOFTWARE_CHECK',actualProviderRequests:0,layer1:score(reference),layer2:score(altered),disagreements:reference.filter((a,i)=>a.status!==altered[i].status||a.types.length!==altered[i].types.length||a.types.some(t=>!altered[i].types.includes(t))).length};
}

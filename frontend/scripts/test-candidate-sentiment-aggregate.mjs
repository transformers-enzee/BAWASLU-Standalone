import assert from 'node:assert/strict';
import {aggregateCandidateSentiment} from '../src/components/intel/candidateSentimentAggregate.mjs';

const days=['2026-12-16','2026-12-17'];
const candidates=[
 {id:1,sources:[
  {date:days[0],source_key:'shared',tone:'positive'},
  {date:days[0],source_key:'neutral',tone:'neutral'},
  {date:days[1],source_key:'conflict',tone:'negative'}]},
 {id:2,sources:[
  {date:days[0],source_key:'shared',tone:'positive'},
  {date:days[0],source_key:'not-classified',tone:null},
  {date:days[1],source_key:'conflict',tone:'positive'},
  {date:days[1],source_key:'unique',tone:'negative'}]}
];
const result=aggregateCandidateSentiment(candidates,days);
assert.deepEqual(result.get(days[0]),{positive:1,neutral:1,negative:0});
assert.deepEqual(result.get(days[1]),{positive:0,neutral:0,negative:1});
assert.deepEqual([...aggregateCandidateSentiment(candidates.slice(0,1),days)].map(x=>x[1]),
 [{positive:1,neutral:1,negative:0},{positive:0,neutral:0,negative:1}]);
console.log('All-candidate sentiment deduplication PASS');

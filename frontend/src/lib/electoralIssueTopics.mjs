import {priorityGroupLabel} from './commandCentrePriority.mjs';

// Same display name in the Issue Topic dropdown and the expected-action breakdown.
export function electoralIssueTopicLabel(key,language){
 return /^[A-Z][A-Z_]+$/.test(key)
  ?priorityGroupLabel({type:'verify',basis:'OFFICER_CORRECTION_BASIS',label:key},language)
  :key;
}

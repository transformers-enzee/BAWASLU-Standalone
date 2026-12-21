import React from 'react';
import {createRoot} from 'react-dom/client';
import '../src/index.css';
import DANIAKnowledgeDepository from '../src/pages/DANIAKnowledgeDepository.jsx';
createRoot(document.getElementById('root')).render(<div style={{padding:16}}><header aria-label="Workspace header" style={{display:'flex',justifyContent:'flex-end',gap:8}}><div id="dania-reviewer-header-slot"/><button type="button">EN</button><button type="button">ID</button></header><DANIAKnowledgeDepository onAskDania={()=>true}/></div>);

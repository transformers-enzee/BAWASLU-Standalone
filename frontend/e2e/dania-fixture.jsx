import React from 'react';
import {createRoot} from 'react-dom/client';
import {MemoryRouter,Routes,Route,Outlet} from 'react-router-dom';
import '../src/index.css';
import DANIAWorkspace from '../src/pages/DANIAWorkspace.jsx';
const access={role:'National Administrator',status:'Active',permissions:{view_intelligence:true},geographic_scope:'Nationwide'};
createRoot(document.getElementById('root')).render(<MemoryRouter initialEntries={['/'+window.location.search]}><Routes><Route element={<Outlet context={{access}}/>}><Route path="*" element={<div style={{padding:16}}><DANIAWorkspace workspace="MANAGEMENT" showKnowledgeTab={new URLSearchParams(window.location.search).get("staging")!=="1"} knowledgeEnabled={new URLSearchParams(window.location.search).get("knowledge")==="1"}/></div>}/></Route></Routes></MemoryRouter>);

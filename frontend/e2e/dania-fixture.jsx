import React from 'react';
import {createRoot} from 'react-dom/client';
import {MemoryRouter,Routes,Route,Outlet} from 'react-router-dom';
import '../src/index.css';
import DANIAAssistant from '../src/pages/DANIAAssistant.jsx';
const access={role:'National Administrator',status:'Active',permissions:{view_intelligence:true},geographic_scope:'Nationwide'};
createRoot(document.getElementById('root')).render(<MemoryRouter><Routes><Route element={<Outlet context={{access}}/>}><Route path="*" element={<div style={{padding:16}}><DANIAAssistant workspace="MANAGEMENT"/></div>}/></Route></Routes></MemoryRouter>);

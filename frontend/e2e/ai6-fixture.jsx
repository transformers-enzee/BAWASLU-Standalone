import React from 'react';
import {createRoot} from 'react-dom/client';
import {MemoryRouter,Routes,Route,Outlet} from 'react-router-dom';
import '../src/index.css';
import AI6Assistant from '../src/pages/AI6Assistant.jsx';
const access={role:'National Administrator',status:'Active',permissions:{view_intelligence:true},geographic_scope:'Nationwide'};
createRoot(document.getElementById('root')).render(<MemoryRouter initialEntries={['/ai-6']}><Routes><Route element={<Outlet context={{access}}/>}><Route path="*" element={<div className="p-4"><AI6Assistant workspace="MANAGEMENT"/></div>}/></Route></Routes></MemoryRouter>);

import React from 'react';
import {createRoot} from 'react-dom/client';
import {MemoryRouter,Routes,Route,Outlet} from 'react-router-dom';
import '../src/index.css';
import AI7Assistant from '../src/pages/AI7Assistant.jsx';
const access={role:'National Administrator',status:'Active',permissions:{view_intelligence:true},geographic_scope:'Nationwide'};
createRoot(document.getElementById('root')).render(<MemoryRouter initialEntries={['/ai-7']}><Routes><Route element={<Outlet context={{access}}/>}><Route path="*" element={<div className="p-4"><AI7Assistant workspace="MANAGEMENT"/></div>}/></Route></Routes></MemoryRouter>);

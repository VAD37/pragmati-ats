import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import './core/styles/tokens.css';
import './core/styles/base.css';
import { App } from './core/App';
import { registerTenant } from './core/tenantSlot';
import * as tenantModule from './tenant';

registerTenant(tenantModule);

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);

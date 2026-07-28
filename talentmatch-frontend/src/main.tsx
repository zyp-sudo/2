import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import App from './App.tsx';
import './index.css';
import './design-repair.css';
import './reference-theme.css';
import './ui-polish.css';
import './homepage-editorial.css';
import './assessment-results.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

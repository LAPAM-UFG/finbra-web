import { StrictMode, lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { basePainel, observatorioFpm } from '../../shared/dominio_site.mjs';
import { App } from './App';
import { definirIdioma, idioma } from './idioma';
import './styles.css';

try {
  const tema = localStorage.getItem('tema');
  if (tema) document.documentElement.dataset.theme = tema;
} catch {
  /* sem armazenamento: segue o tema do sistema */
}

const Fpm = lazy(() => import('./pages/ObservatorioFpm'));
const fpm = observatorioFpm(window.location.pathname, window.location.hostname);

// o idioma salvo (com o dicionário de contas, se for inglês) entra antes do primeiro render
definirIdioma(fpm ? 'pt' : idioma(), !fpm).finally(() =>
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <BrowserRouter basename={fpm ? undefined : basePainel(window.location.hostname) || undefined}>
        {fpm ? <Suspense fallback={<p className="carregando">Abrindo o Observatório do FPM…</p>}><Fpm /></Suspense> : <App />}
      </BrowserRouter>
    </StrictMode>,
  ),
);

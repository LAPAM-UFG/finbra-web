// O portal institucional é independente; o painel usa o prefixo apenas nos novos hosts.
export const PORTAL_LAPAM = 'https://lapam.goias.ufg.br/';
export const DOMINIO_PAINEL = 'www.lapamdados.com.br';
export const basePainel = hostname =>
  ['lapamdados.com.br', DOMINIO_PAINEL].includes(hostname) ? '/painel' : '';
export const caminhoPainel = (pathname, hostname) => {
  const base = basePainel(hostname);
  return base && (pathname === base || pathname.startsWith(base + '/'))
    ? pathname.slice(base.length) || '/' : pathname;
};

// Rota independente do observatório, sem interferir no painel histórico.
export const observatorioFpm = (pathname, hostname) => !!basePainel(hostname) && /^\/fpm\/?$/.test(pathname);

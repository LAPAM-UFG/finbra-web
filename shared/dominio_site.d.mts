export const PORTAL_LAPAM: string;
export const DOMINIO_PAINEL: string;
export function basePainel(hostname: string): string;
export function caminhoPainel(pathname: string, hostname: string): string;

export function observatorioFpm(pathname: string, hostname: string): boolean;

import assert from 'node:assert/strict';
import { test } from 'node:test';
import { pc, dependencia, classificar, grupoPc, grupoDep } from '../src/observatorio_fpm';
import { observatorioFpm } from '../../shared/dominio_site.mjs';
test('o indicador per capita tem numerador alinhado e trata zeros e ausência separadamente',()=>{
 assert.equal(pc({fpm:1000,fpm_pc_num:800,fpm_pc_real_num:1600,populacao_fpm:20},'fpm'),40);
 assert.equal(pc({fpm_pc_num:800,fpm_pc_real_num:1600,populacao_fpm:20},'fpm',true),80);
 assert.equal(pc({fpm:1000,populacao_fpm:20},'fpm'),null);
 assert.equal(pc({fpm_pc_num:0,populacao_fpm:20},'fpm'),0);
 assert.equal(pc({fpm_pc_num:100,populacao_fpm:0},'fpm'),null);
});
test('dependência usa a interseção, nunca a razão de totais isolados',()=>{
 assert.equal(dependencia({fpm:200,receita_corrente:300,fpm__receita_corrente_num:100,fpm__receita_corrente_den:250}),.4);
 assert.equal(dependencia({fpm:200,receita_corrente:300}),null);
 assert.equal(dependencia({fpm__receita_corrente_num:0,fpm__receita_corrente_den:250}),0);
});
test('pares usam razões de somas e ignoram população ausente',()=>{
 const rows=[{fpm_pc_num:100,populacao_fpm:5,fpm__receita_corrente_num:100,fpm__receita_corrente_den:200},{fpm_pc_num:900,populacao_fpm:90,fpm__receita_corrente_num:300,fpm__receita_corrente_den:900},{fpm_pc_num:1000,populacao_fpm:null}];
 assert.equal(grupoPc(rows,'fpm'),1000/95);assert.equal(grupoDep(rows),400/1100);
 assert.equal(grupoPc([],'fpm'),null);assert.equal(grupoDep([]),null);
});
test('ranking mantém empate e zero; ausência fica fora',()=>{
 const rows=[{nome:'B',fpm_pc_num:20,populacao_fpm:10},{nome:'A',fpm_pc_num:10,populacao_fpm:5},{nome:'C',fpm_pc_num:0,populacao_fpm:5},{nome:'D',fpm_pc_num:null,populacao_fpm:5}];
 assert.deepEqual(classificar(rows,r=>pc(r,'fpm')).map(x=>[x.r.nome,x.pos]),[['A',1],['B',1],['C',3]]);
});
test('rota independente somente nos hosts novos e caminho exato',()=>{
 assert.ok(observatorioFpm('/fpm','www.lapamdados.com.br'));
 assert.ok(observatorioFpm('/fpm/','lapamdados.com.br'));
 assert.ok(!observatorioFpm('/painel/fpm','www.lapamdados.com.br'));
 assert.ok(!observatorioFpm('/fpm','finbra-web.luanviniciusbernardelli.workers.dev'));
});

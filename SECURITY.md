# Segurança e publicação de dados

O LAPAM Dados é um projeto de ciência aberta. A API e o código permanecem públicos; os dados devem ser avaliados para divulgação antes de entrarem nas camadas públicas (`silver/`, `gold/`). Não colocar nelas microdados restritos, credenciais, conversas, logs internos ou backups.

## Operação e implantação

- Manter o bucket R2 privado também no painel da Cloudflare (sem endpoint público direto); o Worker é a única entrada pública.
- Gerenciar credenciais no GitHub Actions e nos secrets dos Workers; limitar cada token ao serviço/bucket necessário, rotacionar quando houver indício de exposição. Não incluir segredos em variáveis do Wrangler, logs, artefatos ou commits.
- No GitHub, exigir PR e verificação de regressões antes do merge em `main`, impedir force-push/exclusão, habilitar verificação de segredos e proteção de push. Revisar acesso e autenticação multifator. Vincular segredos de produção a um ambiente restrito à branch principal, após migrar e testar as credenciais dos workflows.
- Os workflows de atualização preservam backups no prefixo privado `backups/actions/` do R2, não no GitHub Actions. Configurar política de ciclo de vida de 90 dias para esse prefixo no R2, sem atingir os dados e índices versionados. Conferir o acesso público direto antes da primeira execução; confirmar recuperação em ambiente de teste.
- Os bindings de controle de requisições do Worker são deliberadamente conservadores (3.000/minuto por IP para dados; 120/minuto por IP para IA). São aproximados e por localidade Cloudflare, não um teto de gastos. Verificar os IDs de namespace na conta, monitorar bloqueios de laboratórios/redes compartilhadas e ajustar com métricas. Não exigir login para download científico.
- A IA reserva a cota diária antes de cada tentativa externa, incluindo tentativas de recuperação. Falha de armazenamento impede a chamada. Tentativas recusadas contam conservadoramente na cota; retentativas automáticas do SDK ficam desativadas.
- Configurar alertas de consumo e limites disponíveis nas contas Cloudflare e Anthropic; não confundir alerta com teto de gastos. Conferir também as políticas do domínio legado.
- Dependabot cria propostas de atualização; revisar e testar antes de publicar. A auditoria npm impede a aprovação automática diante de alertas altos/críticos. A varredura do histórico Git usa Gitleaks com relatório redigido e sem publicação dos valores ou caminhos; revisar eventuais alertas em ambiente privado.

## Divulgação responsável

Relatar suspeitas de segurança de forma privada aos mantenedores do repositório. Não anexar credenciais ou registros individuais a issues públicas. Em caso de exposição de uma chave, revogá-la/rotacioná-la antes de tratar o histórico; remover um arquivo da versão atual não invalida a chave nem elimina cópias antigas.

# Documentação do Tabeleão

- `arquitetura/`: base funcional e registros técnicos da arquitetura.
  - `arquitetura/BACKEND_CAMADAS.md`: especificação obrigatória de camadas, responsabilidades e regra de dependência para código novo ou refatorado do backend.
  - `arquitetura/BACKEND_TESTES.md`: como testar cada camada e estado da linha de base da suíte.
  - `arquitetura/CONSULTA_MODULO.md`: como ficou o módulo Consulta migrado (estrutura, diagramas, verificação e pendências).
  - `arquitetura/ENDURECIMENTO.md`: controles de segurança, sessão, banco e operação do piloto.
  - `arquitetura/ANALISE_DOCUMENTAL_V2.md`: proposta de caso persistente, chat e fila documental.
  - `arquitetura/IA_EXTERNA_ACERVOS_E_ANALISE_PRIVADA.md`: separação do acervo institucional externo e análise de casos com ocultação local, isolamento, retenção e critérios de aceite.
- `operacao/`: instruções destinadas à administração local do sistema.
  - `operacao/AMBIENTE_VM.md`: sistema operacional, recursos detectados e divergências da VM do piloto.
  - `operacao/TESTE_GEMINI_CAPACIDADE_2026-11-18.md`: ensaio sintético local com uma e cinco consultas Gemini simultâneas, para comparação posterior com a VM.
- `planejamento/`: etapas, checkpoints e continuidade do projeto.
  - `planejamento/REQUISITOS_PERSISTENCIA_CASOS_E_MINUTAS.md`: exigências do Tabelião para cotejar os campos do MVP, retomar análises e persistir/versionar minutas.
  - `planejamento/PLANO_IA_HIBRIDA_VM_PRIVACIDADE_CAPACIDADE_2026-10-20.md`: baseline de auditoria da VM e capacidade para 5–6 funcionários; a arquitetura por acervo foi detalhada no documento de IA externa acima.
  - `planejamento/PLANO_GEMINI_PRIVACIDADE_E_AUDITORIA_SEGURANCA.md`: auditoria de segurança anterior; o desenho de integração externa foi supersedido pelo replanejamento acima.

Documentos jurídicos e arquivos operacionais não devem ser armazenados nesta pasta.

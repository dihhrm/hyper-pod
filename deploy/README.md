# Deploy — funding-carry pod

Mesmo código roda local ou 24/7 num servidor. Modo **paper** não precisa de chaves nem libs.

## Rodar na sua máquina
```bash
cd live
python3 run.py                 # paper + dashboard em http://localhost:8787
python3 run.py --once          # um tick e sai (teste)
python3 run.py --port 9000     # outra porta
```
Modo live (execução real — leia os avisos):
```bash
pip install -r requirements.txt
export HL_PRIVATE_KEY=0x...     # carteira que opera na HL
python3 run.py --mode live --yes-live
```

## Rodar 24/7 no Hetzner Cloud
1. **Criar servidor:** Hetzner Cloud → CX22 (2 vCPU/4GB, ~€4/mês) com Ubuntu 24.04.
2. **Copiar o projeto:**
   ```bash
   ssh root@SEU_IP 'adduser --disabled-password --gecos "" pod && mkdir -p /opt/hyper_bot'
   scp -r live root@SEU_IP:/opt/hyper_bot/        # paper roda só com stdlib
   ssh root@SEU_IP 'chown -R pod:pod /opt/hyper_bot'
   ```
3. **Config:** crie `/opt/hyper_bot/live/.env` a partir de `.env.example`
   (em live: `pip install -r requirements.txt` e `HL_PRIVATE_KEY` no .env).
4. **Serviço systemd:**
   ```bash
   scp deploy/funding-pod.service root@SEU_IP:/etc/systemd/system/
   ssh root@SEU_IP 'systemctl daemon-reload && systemctl enable --now funding-pod'
   ssh root@SEU_IP 'systemctl status funding-pod && journalctl -u funding-pod -f'
   ```
5. **Ver o dashboard com segurança (sem expor a porta):** o dashboard não tem autenticação,
   então NÃO abra a porta no firewall. Use um túnel SSH:
   ```bash
   ssh -L 8787:localhost:8787 pod@SEU_IP
   # abra http://localhost:8787 na sua máquina
   ```

## Operação
- Logs: `journalctl -u funding-pod -f` ou `live/state/pod.log`.
- Estado atual: `live/state/state.json`.
- Reiniciar: `systemctl restart funding-pod`. Para: `systemctl stop funding-pod`.
- O serviço reinicia sozinho em falha (`Restart=always`).

> Segurança: a chave privada fica só no `.env` do servidor (modo 600, dono `pod`).
> Comece sempre em `paper`; só passe para `live` após validar o comportamento no dashboard.

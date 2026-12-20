# 開発端末から本番DBへのVPN接続

## 目的と構成

開発用Windows端末から、OCI上のStrongSwan VPNを経由してオンプレミスの本番DBへ接続する構成を記録します。動作確認だけの調査やエラー対応の履歴は省略し、接続に必要な設定変更を中心に記載します。

## 接続構成図

次の図は構成だけを示し、実際のIPアドレス、ホスト名、接続名、ポート番号は記載していません。

```text
開発用端末
    │
    │ IKEv2 / IPsec (クライアント証明書)
    ▼
OCI VPNゲートウェイ
    ▲
    │ IKEv2 / IPsec (NetworkManager / StrongSwan)
    │
オンプレミス本番サーバー
    │ Dockerのポート公開
    ▼
PostgreSQLコンテナ
```

DB通信の経路: 開発用端末 → OCI VPNゲートウェイ → オンプレミス本番サーバー → PostgreSQLコンテナ

> この図は一般化していますが、以下の手順には実際のIPアドレス、VPN接続名、証明書名、ポート番号が含まれます。公開リポジトリへ掲載する場合は、それらもプレースホルダーに置き換えてください。

| 項目 | 値 |
| --- | --- |
| Windows VPNプロファイル | `Personyx-OCI-Dev-Cert` |
| Windows VPNアドレス | `192.168.4.1` |
| pyhubのNetworkManager VPN接続 | `badcompany2-IKEv2-tls` |
| pyhub VPNアドレス | `192.168.4.201` |
| DBのホスト公開ポート | `5211` |
| PostgreSQLコンテナポート | `5432` |

## 1. Windows用クライアント証明書を発行・登録する

### CSRの作成

リポジトリ内の[dev-personyx-vpn.inf](../personyx-service/scripts/vpn/dev-personyx-vpn.inf)をWindows端末へコピーし、管理者PowerShellでCSRを作成します。実行例は[exec-example.txt](../personyx-service/scripts/vpn/exec-example.txt)にもあります。

```powershell
certreq.exe -machine -new `
  C:\Users\kaioman\personyx-vpn\dev-personyx-vpn.inf `
  C:\Users\kaioman\personyx-vpn\dev-personyx-vpn.csr
```

このINFでは、クライアント認証とIPsec IKE IntermediateのEKUを指定します。`MachineKeySet=true`により秘密鍵はWindowsのコンピューターキー保管領域に作成され、`Exportable=false`によりエクスポート不可です。CAへ渡すのは`.csr`だけです。秘密鍵や秘密鍵を含むPFXは転送しません。

### CAでの署名とWindowsへの登録

1. CSRをSSHなど承認済みの安全な経路でCAホストへ転送します。CA秘密鍵は転送しません。
2. CAでCSRを確認し、`Client Authentication` EKU (`1.3.6.1.5.5.7.3.2`) を含めて署名します。利用するのは、このEKUを含む再発行後の証明書です。
3. 発行されたクライアント証明書をWindowsのローカルコンピューター個人ストアへ登録し、CA証明書をローカルコンピューターの信頼されたルート証明機関ストアへ登録します。クライアント証明書の登録時は、CSR作成時の秘密鍵との関連付けを維持してください。

管理者PowerShellでの登録例です。先にCA証明書を登録し、続けて署名済み証明書をCSRに対応するコンピューター証明書として受け入れます。

```powershell
certutil.exe -addstore -f Root `
  C:\Users\kaioman\personyx-vpn\ca-cert.pem
certreq.exe -accept -machine `
  C:\Users\kaioman\personyx-vpn\dev-personyx-vpn-cert-v2.pem
```

登録後、クライアント証明書が秘密鍵を持つこと (`HasPrivateKey=True`) と、Client Authentication EKUを持つことを確認します。

## 2. OCI StrongSwanに証明書認証接続を追加する

既存のEAP認証接続は変更せず、Windowsのマシン証明書用に専用のIKEv2接続`ikev2-vpn-machine-cert-dev`を追加します。

- 認証方式: ローカル・リモートとも公開鍵証明書 (`pubkey`)
- リモートID: `CN=dev-personyx-vpn`
- クライアント証明書の発行元CA: `kaioman-CA`
- Windows VPNプロファイルのIKE/ESP提案と整合する暗号設定を使用

OCI側のChild SAセレクターには、既存の`10.0.0.0/24`に加えてVPN内の相手側アドレスを含めます。今回の接続では、既存接続も含めて次の値を設定しました。

| OCIの接続名 | `leftsubnet`に追加したVPNアドレス |
| --- | --- |
| `ikev2-vpn-machine-cert-dev` | `192.168.4.201/32` |
| `tls-kaioman` | `192.168.4.1/32` |

変更後にStrongSwan設定を再読み込みし、対象クライアントを再接続します。既存の他の接続設定や認証方式は、この作業のために置き換えません。

## 3. Windows VPNプロファイルを設定する

WindowsにIKEv2 VPNプロファイル`Personyx-OCI-Dev-Cert`を作成し、発行済みのコンピューター証明書をクライアント認証に使用します。

OCI StrongSwanとの提案不一致を避けるため、このプロファイルのIPsec設定を次の値に合わせます。管理者PowerShellで実行します。

```powershell
Set-VpnConnectionIPsecConfiguration `
  -ConnectionName "Personyx-OCI-Dev-Cert" `
  -AuthenticationTransformConstants SHA256128 `
  -CipherTransformConstants AES256 `
  -DHGroup Group14 `
  -EncryptionMethod AES256 `
  -IntegrityCheckMethod SHA256 `
  -PfsGroup None `
  -Force
```

接続時にIKE認証資格情報が受け付けられない場合、クライアント証明書の選択・秘密鍵との関連付け、CA証明書の信頼、接続先ID、StrongSwan側の認証方式が一致していることを確認します。

## 4. pyhubのNetworkManager VPN接続を維持する

pyhubは`badcompany2-IKEv2-tls`というNetworkManager管理のStrongSwan接続を使用し、VPNアドレス`192.168.4.201`を持ちます。`ipsec statusall`はこのNetworkManager接続の状態を表示しない場合があるため、接続管理はNetworkManagerの既存プロファイルで行います。

Windows側とpyhub側をそれぞれ再接続し、OCI経由で両方のVPNアドレスが通信セレクターに含まれる状態にします。

## 5. DBへの接続先

開発WindowsからはVPN接続後、pyhubのVPNアドレスと公開ポートを接続先にします。

```text
Host: 192.168.4.201
Port: 5211
```

TCP接続確認では、Windowsの送信元が`192.168.4.1`となり、`192.168.4.201:5211`への接続が成功しました。これはTCP到達性の確認であり、PostgreSQLのユーザー認証や権限の確認とは別です。

## DBポートの公開制限 — 未実施

この文書作成時点では、DBポートの公開範囲はまだ制限されていません。

- Composeは`0.0.0.0:5211:5432`に変更済みです。本番環境ではIPv4の全アドレスで待ち受け、IPv6の`[::]:5211`では待ち受けないことを確認しました。
- 開発Windows (`192.168.4.1`) から本番DB (`192.168.4.201:5211`) へのTCP接続は成功しています。
- `DOCKER-USER`に制限ルールはありません。UFWに5211番の許可行がないことだけでは、Docker公開ポートへの制限を保証できません。
- `netfilter-persistent`は導入されていません。再起動後も維持されるルール設定は未決定です。
- 接続元は、開発Windowsの`192.168.4.1/32`だけを許可する方針です。

IPv6公開を止めるCompose変更は適用済みですが、IPv4の接続元制限は未実施です。完了するまでは「VPN接続元だけに制限済み」と扱わないでください。

1. `DOCKER-USER`で、公開ポート5211への通信を送信元`192.168.4.1/32`だけ許可するルールを設定します。
2. Docker再起動後にもルールが適用される永続化方法を構成します。
3. 開発端末からは接続でき、許可していない送信元からは接続できないことを確認します。

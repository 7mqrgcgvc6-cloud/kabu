INVEST MASTER PRO v7 Multi User

追加内容:
- ユーザー登録
- ログイン/ログアウト
- パスワード暗号化保存
- ユーザーごとの保有銘柄
- ユーザーごとの監視銘柄
- ユーザーごとの手入力価格
- SQLite保存
- Render公開対応

ローカル起動:
py -3.12 -m pip install -r requirements.txt
py -3.12 app.py

ブラウザ:
http://127.0.0.1:8501

初期テスト用:
ID: admin
PASS: invest123

Render本番の注意:
- GitHubは必ずPrivate
- SECRET_KEYをRender環境変数に設定
- 本番で初期adminを作りたくない場合は DISABLE_DEFAULT_USER=1
- SQLiteはRender無料環境だと永続化が弱いので、本気運用はPostgreSQL移行推奨


v7.1 UI FIX:
- 保有銘柄追加ボタン表示修正
- 監視銘柄追加ボタン表示修正
- 青ボタン文字消え修正
- 保有ページ内クイック追加フォーム追加

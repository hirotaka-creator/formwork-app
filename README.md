# formwork-app

型枠支保工の概算検討ロジックを提供する Python モジュール + Streamlit UI です。

## できること


=======
- 自動計算（根太→大引→支柱を順次算出）
- 応力度・たわみ・安全判定（OK/NG）表示
- 水平安定計算
- 計算書形式の表示

## Web UI（Mac / Windows）

### 1) インストール

```bash
python -m pip install -r requirements.txt
```

### 2) 起動

```bash
streamlit run ui_streamlit.py
```

ブラウザで表示される画面から、以下を入力できます。

- スラブ厚さ
- 床面積（X方向、Y方向）
- 支柱高さ
- 材料選択（せき板・根太・大引）

自動計算結果として以下を表示します。

- 根太間隔
- 大引間隔
- 支柱間隔
- 応力度
- たわみ
- 安全判定（OK / NG）

## 設計ルール

- せき板：単純支持
- 根太：半固定支持（等分布荷重）
- 大引：半固定支持（等分布荷重）
- 支柱：許容支持力以内

## テスト

```bash
python -m unittest -v
```

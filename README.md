# 我的记账本

第一版个人记账网页，支持文字记账、月度统计和语音识别记账。

## 启动

1. 在本目录创建 `.env`，填写 Gemini API 密钥。
2. 安装依赖：

```text
python -m pip install -r requirements.txt
```

3. 启动：

```text
python -m streamlit run app.py
```

## 语音记账

点击左侧「点击录音」，例如说“今天午饭花了 35 元”，再点击「识别语音并填入表单」。识别结果需要人工检查后保存。

# data/ 目录说明

本目录存放每期算法实践的原始数据、结果与图表；编号与 `src/` 中的实践代码一一对应。

## 为什么 PNG 以 `.png.b64` 文本归档

本仓库通过 GitHub 连接器写入，其接口只接受文本内容，无法直接提交二进制 PNG。因此历史结果图
以 **base64 文本**（`*.png.b64`）保存，内容零损失，可随时还原为原始 PNG：

```bash
python -c "import base64,sys;open(sys.argv[1],'wb').write(base64.b64decode(open(sys.argv[2],encoding='ascii').read()))" 006_cfo_gain.png 006_cfo_gain.png.b64
```

`docs/weekly/2026-12-25.html`（第 003 期）已把三张 #006 结果图内联为 `data:image/png;base64,...`，
单文件即可独立打开与分享，不依赖任何外部图片路径。

## 口径

- 合成数据必须标注，不得冒充实测；#006 全部为合成数据。
- CSV 曲线与 JSON 指标是实践结果的原始记录，周报中的数字以此为准。

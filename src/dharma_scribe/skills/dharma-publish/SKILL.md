---
name: dharma-publish
description: 从同一版全书底稿输出 PDF 和 EPUB，检查版式、内部说明及交付清单。
---

# dharma-publish

已有课程先运行 `dharma-scribe workflow status "{course}"`。只用本机工具。资料外传须另行确认。将花括号参数替换为当前工程对应的实际值，逐步核对输出，不整段执行。

## 输入

需要完整底稿、对应校验目录、出版配置和所选规格。将 configs/publishing.template.json 复制到 publishing.json 并填写署名、版次及内部说明。PDF 另需出版依赖及有嵌入依据的字体。

## 命令

```text
dharma-scribe publish "{course}" --manuscript "{manuscript}" --validation "{validation}" --profile all
```

## 输出与验收

dist/publish-* 中查 manifest.json 及各规格 checks.json。核对实际文件、摘要、导航、阅读次序、正文与留白，查看 feedback.csv。无禅修轨时跳过独立手册。将读者文件与内部来源清单分开。

## 人工判断

署名、引用裁定、外传、试印及反馈结论均由负责人决定。有内容待核时只在明确需要校样时加 --proof，禁止标成定稿。未实测设备标记待测。

## 异常恢复

检查失败先读 issues.json。字体缺失或权限不明时换用许可明确的配置。输入失效回 dharma-edit 复核，不改原底稿或覆盖旧印本。

## 虚构微型课演练

只用于按手册创建的独立演练课程。

```demo
dharma-scribe publish "{course}" --manuscript "{manuscript}" --validation "{validation}" --profile epub-reflowable
```

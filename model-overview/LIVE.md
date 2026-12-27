# 模型总览和源码

从工具目录运行：

```sh
python3 -m tool serve REPO MODEL --spec OVERVIEW_JSON --port 8769
```

`REPO` 是模型仓库，`MODEL` 是仓库内入口 Python 文件，`OVERVIEW_JSON` 是已核对的总览描述。服务启动时加载描述，浏览器点击任意节点可查看当前源码。节点有多处证据时，可在源码面板切换。

模型改动后，在你使用的 AI 对话或编辑器中让 AI 对照最新源码更新总览描述并保存到原路径。再点击页面上的「更新总览」，服务会验证并加载文件，成功后重新渲染。浏览器普通刷新会重新读取当前已发布的图。描述无效时，页面会提示错误并继续显示上次总览。

服务监测模型入口和描述引用的源码文件。检测到变更时提示图待更新，仍可点击节点读取当前文件。旧行号会按文件差异映射到当前行号。若对应代码已删除，面板会提示更新描述。

页面只读源码和描述，启动与更新无需 AI 登录。OneTrans V15 的演示地址为 [模型总览](http://127.0.0.1:8769/)。

## 比较两个模型

```sh
python3 -m tool validate specs/rankmixer-to-onetrans.json
python3 -m tool render specs/rankmixer-to-onetrans.json -o comparison.html
python3 -m tool serve-compare specs/rankmixer-to-onetrans.json \
  --left LEFT_REPO LEFT_MODEL --right RIGHT_REPO RIGHT_MODEL --port 8770
```

本机运行时打开 [模型结构对比](http://127.0.0.1:8770/)。已部署的实例见 [any1 内网对比页](http://tianpouyang-any1.devcloud.woa.com:8770/)。左右图按「左 → 右」阅读。点击节点或连线，顶部会显示差异说明和两侧对应项。节点旁的源码按钮读取该侧当前工作树，离线 HTML 显示文件与行号。窄屏可横向滚动。AI 工具更新比较描述和引用的总览后，点击「更新对比」加载；校验失败时页面保留已发布的对比。

点击「全屏查看」可进入浏览器全屏，点击「退出全屏」或按 Esc 返回。浏览器限制全屏时，页面在当前窗口放大图，可点「退出放大」或按 Esc 返回。

在内网提供服务时，用 `--bind` 指定服务器的内网地址，并用 `--allowed-host` 指定访问域名。

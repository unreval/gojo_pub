# Dreamlight 设计稿（参考用 HTML）

这些文件是从设计画布「Gojo 聊天页 UI 方向」里导出的设计稿，每个文件对应一个画面，尺寸是 390×844 的手机屏幕。

- 它们是**视觉参考**，不是要运行的代码。里面的 `<x-dc>`、`{{...}}`、`<script type="text/x-dc">` 是画布编辑器自己的语法，不用照搬。
- 颜色、间距、圆角、字号、阴影、毛玻璃参数，以这些文件里写的值为准。
- 文案是示例，接真实数据时替换掉。
- 画布地址（只有项目主人能打开）：https://claude.ai/artifact/Kd7d65jDvVvbgGUAEukpjf

## 第一期要做的画面

| 文件 | 画面 |
|---|---|
| `GlassHome.dc.html` | 首页（风格基准：A+ 手帐 × 毛玻璃） |
| `PullHome.dc.html` / `PullDrawer.dc.html` | 首页顶部提示可下拉 / 下拉后的小工具抽屉 |
| `ChatList.dc.html` | 消息：多角色列表，下拉出现小工具 |
| `GlassChat.dc.html` | 聊天页（风格基准） |
| `ChatPlus.dc.html` | 聊天：点 + 展开功能面板 |
| `ChatSettings.dc.html` | 聊天设置（第一期只做其中一部分，见说明） |
| `CharEdit.dc.html` | 编辑角色（声音 ID + 语音模型） |
| `Settings2.dc.html` | 设置（账户与余额版） |
| `SwitchMain.dc.html` | 更换主角色（弹层） |
| `ThemeSettings.dc.html` | 外观：浅色 / 深夜 + 5 种主题色，**颜色以这个文件为准** |
| `DarkHome.dc.html` / `DarkChat.dc.html` | 深夜模式首页 / 聊天 |
| `Memory.dc.html` | 记忆 · 他记得的（含"慢慢淡忘"） |
| `Ledger.dc.html` | 记账 |
| `GlassDay.dc.html` | 他的一天 |
| `Login.dc.html` / `Register.dc.html` | 登录 / 注册（含报错示例） |
| `GlassMe.dc.html` | 旧版"我的"页的功能收纳，用来对照功能有没有漏掉 |

## 以后才做（第一期只放占位页，或者不做）

`Moments.dc.html` 朋友圈、`Sticky.dc.html` 便利贴、`Membership.dc.html` 会员与充值、`ModelSource.dc.html` 模型来源、`ChatSticker.dc.html` 表情包、`ChatBg.dc.html` 聊天背景、`ChatSearch.dc.html` 查找聊天记录。

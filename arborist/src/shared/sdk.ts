/**
 * `@arborist/sdk` 的**唯一**入口垫片（本仓内消费）。
 *
 * 为什么是相对路径而不是包引用：`arborist/sdk` 没有进根 pnpm workspace——它的安装会
 * 把 Electron 45 与一整套 electron-vite 拖进 Hertz 的依赖图，而 SDK 本身零依赖。
 * 一旦某台机器能正常 `pnpm install`（或有了私有 registry），这里换成
 * `export * from '@arborist/sdk'` 即可，**调用方一行都不用改**。
 *
 * 所以规则是：全仓只有这个文件可以直接引用 SDK 源码路径；其余代码从本模块 import。
 * 判据在 `tests/contract-fixture.test.ts`：它断言没有第二个文件这么干。
 */

export * from '../../sdk/src/index'

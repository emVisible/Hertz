/**
 * `@arborist/sdk` 的**唯一**入口垫片（前端消费）。
 *
 * 为什么是相对路径：SDK 没有进根 pnpm workspace——它零运行时依赖，而 `arborist/`
 * 那一侧装着 Electron 45 与 electron-vite，合并进同一个依赖图只会让两边的发版互相牵制。
 * 等这台机器能正常 `pnpm install`（或有私有 registry）时，这里换成
 * `export * from '@arborist/sdk'` 即可，调用方一行都不用改。
 *
 * 规则：全仓只有这个文件可以直接引用 SDK 源码路径；其余代码从本模块 import。
 */

export * from '../../../arborist/sdk/src/index'

import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    // sdk/ 是本仓内的独立包（零运行时依赖），但它的判据必须跟 Lifecycle 一起跑：
    // 分成两道门禁的话，SDK 的测试最容易被「这次没动它」跳过，然后悄悄烂掉。
    include: ['tests/**/*.test.ts', 'sdk/tests/**/*.test.ts'],
    environment: 'node',
    testTimeout: 20000,
    hookTimeout: 20000
  }
})

const { defineConfig } = require('@vue/cli-service')
module.exports = defineConfig({
  transpileDependencies: true
})
// // vue.config.js
// module.exports = {
//   // ✅ 正确位置
//   configureWebpack: {
//     watchOptions: {
//       ignored: [
//         '**/node_modules/**',
//         '**/.git/**',
//         '**/backend/**',      // 你的后端目录（按实际名称改）
//         '**/data/**',         // 体积很大的数据/输出目录可一起忽略
//       ],
//     },
//   },
// };

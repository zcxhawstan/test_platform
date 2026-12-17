<template>
  <el-config-provider :locale="locale">
    <router-view />
  </el-config-provider>
</template>

<script setup>
import { ref } from 'vue'
import zhCn from 'element-plus/es/locale/lang/zh-cn'

const locale = ref(zhCn)
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body, #app {
  width: 100%;
  height: 100%;
  font-family: var(--font-sans);
  font-size: 14px;
  line-height: 1.55;
  color: #101a2c;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

/* 柔和的水色背景衬托玻璃边缘，数据区保持清晰。 */
body {
  background-color: #eaf3f6;
  background-image:
    radial-gradient(ellipse at 2% 0%, rgba(119, 188, 211, 0.28), transparent 48%),
    radial-gradient(ellipse at 100% 95%, rgba(167, 211, 222, 0.34), transparent 52%),
    linear-gradient(125deg, #e4eff4, #f4f8fa 55%, #e7f1f4);
  background-attachment: fixed;
}
</style>

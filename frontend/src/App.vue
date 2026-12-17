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
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
}

/* 页面底层渐变背景：供玻璃卡片透出 */
body {
  background-color: #e8ecf5;
  background-image:
    radial-gradient(circle at 12% 18%, rgba(129, 140, 248, 0.35), transparent 42%),
    radial-gradient(circle at 88% 82%, rgba(56, 189, 248, 0.30), transparent 45%),
    radial-gradient(circle at 72% 12%, rgba(244, 114, 182, 0.18), transparent 38%),
    linear-gradient(135deg, #eef2fb 0%, #e3e9f7 45%, #e8eef8 100%);
  background-attachment: fixed;
}
</style>

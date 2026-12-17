<template>
  <div class="login-container">
    <div class="left-background">
      <img
        src="https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=modern%203D%20test%20platform%20interface%20with%20blue%20theme%2C%20clean%20design%2C%20technology%20concept&image_size=landscape_16_9"
        alt="测试平台"
        class="background-image"
      />
    </div>

    <div class="right-form">
      <div class="login-card">
        <div class="card-header">
          <h2>登录测试平台</h2>
          <p class="login-subtitle">使用平台账号进入</p>
        </div>
        
        <div class="form-item">
          <label for="login-username">账号</label>
          <input
            id="login-username"
            autocomplete="username"
            type="text"
            placeholder="请输入账号" 
            class="form-input"
            v-model="form.username"
            @keyup="handleKeyUp"
          />
        </div>
        
        <div class="form-item">
          <label for="login-password">密码</label>
          <input
            id="login-password"
            autocomplete="current-password"
            type="password"
            placeholder="请输入密码" 
            class="form-input"
            v-model="form.password"
            @keyup="handleKeyUp"
          />
        </div>
        
        <div class="form-item">
          <button 
            class="login-button"
            @click="handleLogin"
            :disabled="loading"
          >
            {{ loading ? '登录中...' : '登录' }}
          </button>
        </div>
        
        <div class="form-item">
          <button class="register-link" @click="handleRegister">没有账号？注册</button>
        </div>
      </div>
    </div>
    
    <!-- 注册对话框 -->
    <el-dialog v-model="registerVisible" title="注册账号" width="400px">
      <el-form :model="registerForm" label-width="80px">
        <el-form-item label="用户名">
          <el-input v-model="registerForm.username" placeholder="请输入用户名" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="registerForm.password" type="password" placeholder="请输入密码" />
        </el-form-item>
        <el-form-item label="确认密码">
          <el-input v-model="registerForm.password_confirm" type="password" placeholder="请确认密码" />
        </el-form-item>
        <el-form-item label="邮箱">
          <el-input v-model="registerForm.email" placeholder="请输入邮箱" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="registerVisible = false">取消</el-button>
        <el-button type="primary" :loading="loading" @click="handleRegisterSubmit">注册</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'

import { ElMessage } from 'element-plus'

const router = useRouter()
const userStore = useUserStore()

const form = ref({
  username: '',
  password: ''
})

const loading = ref(false)

const handleLogin = async () => {
  if (!form.value.username.trim() || !form.value.password.trim()) {
    ElMessage.error('请输入账号和密码')
    return
  }

  try {
    loading.value = true
    const response = await userStore.login(form.value)
    
    if (response.code === 200) {
      ElMessage.success('登录成功')
      router.push('/')
    } else {
      ElMessage.error(response.message || '登录失败')
    }
  } catch (error) {
    // 检查错误对象中是否包含后端返回的错误信息
    if (error.response && error.response.data) {
      ElMessage.error(error.response.data.message || '登录失败')
    } else if (error.message) {
      ElMessage.error(error.message)
    } else {
      ElMessage.error('网络错误，请检查服务器连接')
    }
    console.error('Login error:', error)
  } finally {
    loading.value = false
  }
}

const handleKeyUp = (event) => {
  if (event.key === 'Enter') {
    handleLogin()
  }
}

const registerVisible = ref(false)
const registerForm = ref({
  username: '',
  password: '',
  password_confirm: '',
  email: ''
})

const handleRegister = () => {
  registerVisible.value = true
}

const handleRegisterSubmit = async () => {
  if (!registerForm.value.username.trim() || !registerForm.value.password.trim() || !registerForm.value.password_confirm.trim() || !registerForm.value.email.trim()) {
    ElMessage.error('请填写完整注册信息')
    return
  }
  
  if (registerForm.value.password !== registerForm.value.password_confirm) {
    ElMessage.error('两次密码不一致')
    return
  }

  try {
    loading.value = true
    const response = await userStore.register(registerForm.value)
    
    if (response.code === 201) {
      ElMessage.success('注册成功，请登录')
      registerVisible.value = false
    } else {
      ElMessage.error(response.message || '注册失败')
    }
  } catch (error) {
    if (error.response && error.response.data) {
      ElMessage.error(error.response.data.message || '注册失败')
    } else if (error.message) {
      ElMessage.error(error.message)
    } else {
      ElMessage.error('网络错误，请检查服务器连接')
    }
    console.error('Register error:', error)
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-container { display: flex; min-height: 100dvh; }
.left-background { flex: 1; min-width: 0; position: relative; overflow: hidden; }
.background-image { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }
.right-form { width: clamp(420px, 36vw, 560px); display: flex; align-items: center; justify-content: center; padding: 48px; background: rgba(245,250,252,.62); backdrop-filter: blur(20px); border-left: 1px solid #fff; }
.login-card { width: 100%; max-width: 380px; padding: 40px 32px; background: rgba(255,255,255,.68); border: 1px solid #fff; border-radius: 24px; box-shadow: 0 24px 60px -32px rgba(23,54,75,.3), inset 0 1px 0 #fff; }
.card-header { margin-bottom: 32px; }
.card-header h2 { color: var(--ink-900); font-size: 26px; font-weight: 700; letter-spacing: -.03em; }
.login-subtitle { margin-top: 8px; color: var(--ink-600); }
.form-item { margin-bottom: 20px; }
.form-item:last-child { margin-bottom: 0; text-align: center; }
.form-item label { display: block; margin-bottom: 8px; color: var(--ink-700); font-size: 13px; font-weight: 600; }
.form-input { width: 100%; padding: 13px 14px; border: 1px solid #c8d9e1; border-radius: 9px; background: rgba(255,255,255,.8); color: var(--ink-900); font: inherit; }
.form-input::placeholder { color: var(--ink-500); }
.form-input:focus { border-color: var(--cobalt); outline: 3px solid rgba(8,127,173,.12); }
.login-button { width: 100%; padding: 13px; border: 1px solid var(--cobalt); border-radius: 9px; background: var(--cobalt); color: #fff; font: inherit; font-weight: 600; cursor: pointer; transition: background .18s; }
.login-button:hover:not(:disabled) { background: var(--cobalt-deep); }
.login-button:disabled { opacity: .65; cursor: wait; }
.register-link { border: 0; background: transparent; color: var(--cobalt-deep); font: inherit; cursor: pointer; }
.register-link:hover { text-decoration: underline; }
@media (max-width: 760px) {
  .login-container { flex-direction: column; }
  .left-background { flex: none; height: 28dvh; min-height: 160px; }
  .right-form { flex: 1; width: 100%; padding: 24px; border-left: 0; border-top: 1px solid #fff; }
  .login-card { padding: 28px 24px; }
  .card-header h2 { font-size: 24px; }
}
</style>

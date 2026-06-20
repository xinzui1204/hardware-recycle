/**
 * 硬件回收通 - 公共 JS
 * API 封装、用户状态、权限、Toast、导航高亮
 */

// ============================================================
// API 请求封装
// ============================================================
const API = {
    /**
     * 发送 API 请求
     * @param {string} url - 请求路径
     * @param {object} options - fetch 选项
     * @returns {Promise<object>}
     */
    request: async function(url, options = {}) {
        const defaultOptions = {
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin'
        };
        const opts = { ...defaultOptions, ...options };
        if (opts.body && typeof opts.body === 'object') {
            opts.body = JSON.stringify(opts.body);
        }

        try {
            const res = await fetch(url, opts);
            if (res.status === 401) {
                localStorage.removeItem('current_user');
                location.href = '/login';
                return { success: false, error: '未登录' };
            }
            return await res.json();
        } catch (err) {
            return { success: false, error: '网络错误，请检查连接' };
        }
    },

    get:    function(url)                   { return this.request(url); },
    post:   function(url, data)             { return this.request(url, { method: 'POST', body: data }); },
    put:    function(url, data)             { return this.request(url, { method: 'PUT', body: data }); },
    del:    function(url)                   { return this.request(url, { method: 'DELETE' }); }
};

// ============================================================
// 用户状态管理
// ============================================================
const User = {
    /** 获取当前用户信息（从 localStorage 或服务器） */
    getCurrent: async function() {
        let user = null;
        try { user = JSON.parse(localStorage.getItem('current_user')); } catch(e) {}

        if (!user) {
            const res = await API.get('/api/me');
            if (res.success) {
                user = res.user;
                localStorage.setItem('current_user', JSON.stringify(user));
            }
        }
        return user;
    },

    /** 检查是否拥有某权限 */
    hasPermission: function(perm) {
        const user = this.getCurrentSync();
        if (!user) return false;
        if (user.role === 'superadmin') return true;
        return (user.permissions || []).includes(perm);
    },

    /** 同步获取用户信息（不请求服务器） */
    getCurrentSync: function() {
        try { return JSON.parse(localStorage.getItem('current_user')); } catch(e) { return null; }
    },

    /** 退出登录 */
    logout: function() {
        localStorage.removeItem('current_user');
        API.post('/api/logout').finally(() => { location.href = '/login'; });
    }
};

// ============================================================
// Toast 提示
// ============================================================
function showToast(message, type = 'info') {
    const container = document.querySelector('.toast-container');
    if (!container) return;

    const iconMap = { success: 'check-circle-fill', error: 'exclamation-circle-fill', warning: 'exclamation-triangle-fill', info: 'info-circle-fill' };
    const bgMap   = { success: 'success', error: 'danger', warning: 'warning', info: 'primary' };

    const id = 'toast-' + Date.now();
    const html = `
        <div id="${id}" class="toast align-items-center text-bg-${bgMap[type] || 'primary'} border-0" role="alert">
            <div class="d-flex">
                <div class="toast-body"><i class="bi bi-${iconMap[type] || 'info-circle-fill'} me-2"></i>${message}</div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
            </div>
        </div>`;
    container.insertAdjacentHTML('beforeend', html);
    const toastEl = document.getElementById(id);
    const toast = new bootstrap.Toast(toastEl, { delay: 3000 });
    toast.show();
    toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
}

// ============================================================
// 底部导航高亮
// ============================================================
function highlightNav() {
    const path = window.location.pathname;
    document.querySelectorAll('.nav-link-bottom, .nav-link-scan').forEach(link => {
        const page = link.dataset.page;
        if (!page) return;
        link.classList.remove('active');
        if (path.includes(page) && page !== 'dashboard') link.classList.add('active');
        if (path === '/' || path === '/dashboard') {
            document.querySelector('[data-page="dashboard"]')?.classList.add('active');
        }
    });
}

// ============================================================
// 页面加载后初始化
// ============================================================
document.addEventListener('DOMContentLoaded', async function() {
    // 高亮导航
    highlightNav();

    // 退出登录
    const btnLogout = document.getElementById('btn-logout');
    if (btnLogout) btnLogout.addEventListener('click', (e) => { e.preventDefault(); User.logout(); });

    // 显示用户信息
    const userInfo = document.getElementById('user-info');
    if (userInfo) {
        const user = User.getCurrentSync();
        if (user) {
            userInfo.textContent = user.nickname || user.username;
            // 超级管理员显示用户管理菜单
            if (user.role === 'superadmin') {
                document.getElementById('menu-users')?.style.setProperty('display', 'block');
            }
        }
    }

    // 注册 Service Worker
    if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('/sw.js').catch(() => {});
    }
});

// 导出全局
window.API = API;
window.User = User;
window.showToast = showToast;

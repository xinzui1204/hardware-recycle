/**
 * 硬件回收通 - 扫码模块
 * 基于 html5-qrcode 库，支持后置摄像头扫码
 */

const Scanner = {
    html5Qrcode: null,
    isScanning: false,
    onScanSuccess: null,  // 扫码成功回调

    /**
     * 初始化扫码器
     * @param {string} elementId - 扫码区域 DOM ID
     * @param {function} onSuccess - 扫码成功回调(解码文本)
     */
    init: function(elementId, onSuccess) {
        this.onScanSuccess = onSuccess;
        this.html5Qrcode = new Html5Qrcode(elementId);
    },

    /**
     * 开始扫码（优先后置摄像头）
     */
    start: async function() {
        if (!this.html5Qrcode || this.isScanning) return;

        const config = { fps: 10, qrbox: { width: 250, height: 250 } };
        const camConfig = { facingMode: 'environment' };  // 后置摄像头

        try {
            await this.html5Qrcode.start(
                camConfig,
                config,
                this._onScanSuccess.bind(this),
                this._onScanError.bind(this)
            );
            this.isScanning = true;
        } catch (err) {
            // 后置摄像头不可用，降级到前置
            try {
                await this.html5Qrcode.start(
                    { facingMode: 'user' },
                    config,
                    this._onScanSuccess.bind(this),
                    this._onScanError.bind(this)
                );
                this.isScanning = true;
            } catch (err2) {
                showToast('无法启动摄像头，请检查权限', 'error');
            }
        }
    },

    /**
     * 停止扫码
     */
    stop: async function() {
        if (!this.html5Qrcode || !this.isScanning) return;
        try {
            await this.html5Qrcode.stop();
            this.isScanning = false;
        } catch (e) {}
    },

    /**
     * 扫码成功处理
     */
    _onScanSuccess: function(decodedText) {
        if (this.onScanSuccess) this.onScanSuccess(decodedText);
    },

    /**
     * 扫码错误（忽略常见错误）
     */
    _onScanError: function(err) {
        // 忽略 QR 未检测到的错误
    }
};

window.Scanner = Scanner;

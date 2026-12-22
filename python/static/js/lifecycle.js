(function () {
  window.Embress = window.Embress || {};

  window.Embress.lifecycle = {
    mounted() {
      this.theme = document.documentElement.getAttribute("data-theme") || "light";
      this.applyTheme();
      // View Transition 过渡期间顶层快照会拦截命中测试，这里把主题按钮的点击手动转发回来
      this._themeClickGuard = (event) =>
        this.handleThemeClickDuringTransition(event);
      document.addEventListener("click", this._themeClickGuard, true);
      this._navResizeHandler = () => this.updateNavIndicator(false);
      window.addEventListener("resize", this._navResizeHandler);
      this.autoAuthenticate();
    },
    beforeDestroy() {
      if (this._themeClickGuard) {
        document.removeEventListener("click", this._themeClickGuard, true);
        this._themeClickGuard = null;
      }
      if (this._navResizeHandler) {
        window.removeEventListener("resize", this._navResizeHandler);
        this._navResizeHandler = null;
      }
      if (this._navRO) {
        this._navRO.disconnect();
        this._navRO = null;
      }
    },
  };

  window.Embress.watch = {
    isAuthenticated(val) {
      if (val) this.$nextTick(() => this.updateNavIndicator(false));
    },
  };
})();

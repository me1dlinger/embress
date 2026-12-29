(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsNavTheme = {
    selectTab(key) {
      if (this.activeTab === key) return;
      this.tabHistory.push(this.activeTab);
      if (this.tabHistory.length > 30) this.tabHistory.shift();
      this.activeTab = key;
      this.$nextTick(() => this.updateNavIndicator(true));
    },
    goBackTab() {
      let prev = this.tabHistory.pop();
      while (prev && prev === this.activeTab) {
        prev = this.tabHistory.pop();
      }
      if (!prev) return;
      this.activeTab = prev;
      this.$nextTick(() => this.updateNavIndicator(true));
    },
    updateNavIndicator(animated = false) {
      const nav = this.$refs.topnav;
      if (!nav) return;
      if (!this._navRO && typeof ResizeObserver !== "undefined") {
        this._navRO = new ResizeObserver(() => {
          this.updateNavIndicator(false);
        });
        this._navRO.observe(nav);
      }
      const active = nav.querySelector(".topnav-item.active");
      if (!active) return;
      const navRect = nav.getBoundingClientRect();
      const rect = active.getBoundingClientRect();
      const left = rect.left - navRect.left + nav.scrollLeft;
      const width = rect.width;
      const prevLeft = this.navIndicatorLeft;
      const prevWidth = this.navIndicatorWidth;
      const moved =
        prevWidth > 0 &&
        (Math.abs(left - prevLeft) > 0.5 || Math.abs(width - prevWidth) > 0.5);
      if (animated && moved) {
        const prevCenter = prevLeft + prevWidth / 2;
        const nextCenter = left + width / 2;
        this.triggerNavFlow(
          nextCenter >= prevCenter ? "right" : "left",
          Math.abs(nextCenter - prevCenter)
        );
      }
      this.navIndicatorLeft = left;
      this.navIndicatorWidth = width;
      if (!this.navIndicatorReady) {
        this.$nextTick(() => {
          requestAnimationFrame(() => {
            this.navIndicatorReady = true;
          });
        });
      }
    },
    triggerNavFlow(direction, distance) {
      const blob = this.$refs.navBlob;
      if (!blob) return;
      this.navFlowDir = direction;
      if (this._navBlobAnim) {
        this._navBlobAnim.cancel();
      }
      const rightward = direction === "right";
      blob.style.transformOrigin = rightward ? "left center" : "right center";
      const stretch = Math.min(1.22, 1 + distance / 500);
      const squeeze = 1 - (stretch - 1) * 0.6;
      const anim = blob.animate(
        [
          { transform: "scaleX(1) scaleY(1)" },
          {
            transform: `scaleX(${stretch.toFixed(3)}) scaleY(${squeeze.toFixed(3)})`,
            offset: 0.42,
          },
          { transform: "scaleX(0.94) scaleY(1.08)", offset: 0.74 },
          { transform: "scaleX(1) scaleY(1)" },
        ],
        { duration: 560, easing: "cubic-bezier(0.22, 1, 0.36, 1)" }
      );
      this._navBlobAnim = anim;
      // 流动时在行进方向冒出一颗小水滴再融入
      try {
        blob.animate(
          [
            { transform: "translateY(-50%) scale(0)", opacity: 0, offset: 0 },
            {
              transform: "translateY(-50%) scale(1.15)",
              opacity: 1,
              offset: 0.3,
            },
            {
              transform: "translateY(-50%) scale(0.2)",
              opacity: 0,
              offset: 0.62,
            },
            { transform: "translateY(-50%) scale(0)", opacity: 0 },
          ],
          {
            duration: 560,
            easing: "ease-out",
            pseudoElement: "::after",
          }
        );
      } catch (e) {
        /* 浏览器不支持伪元素动画时忽略水滴 */
      }
    },
    applyTheme() {
      document.documentElement.setAttribute("data-theme", this.theme);
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta) meta.setAttribute("content", this.theme === "dark" ? "#0f1013" : "#f7f7f8");
    },
    toggleTheme(event, originPoint) {
      const active = this._themeVT;
      const activeRunning =
        active &&
        (!active.anim ||
          (active.anim.playState !== "finished" &&
            active.anim.playState !== "idle"));

      // 当前过渡还在播放：不打断它，只记录最后一次点击的目标，等本轮结束后再执行
      if (activeRunning) {
        const base = this._themeQueuedTarget || this.theme;
        this._themeQueuedTarget = base === "dark" ? "light" : "dark";
        if (
          event &&
          typeof event.clientX === "number" &&
          (event.clientX || event.clientY)
        ) {
          this._themeQueuedPoint = { x: event.clientX, y: event.clientY };
        }
        return;
      }

      const nextTheme = this.theme === "dark" ? "light" : "dark";
      const commit = () => {
        this.theme = nextTheme;
        localStorage.setItem("theme", nextTheme);
        this.applyTheme();
      };
      const reduceMotion =
        window.matchMedia &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;

      // 新过渡开始前清理遗留的排队
      this._themeQueuedTarget = null;
      this._themeQueuedPoint = null;

      if (typeof document.startViewTransition !== "function" || reduceMotion) {
        this._themeVT = null;
        commit();
        return;
      }
      // 以点击位置为圆心（键盘触发时取按钮中心），半径覆盖到离圆心最远的视口角落
      let x = window.innerWidth / 2;
      let y = window.innerHeight / 2;
      if (
        originPoint &&
        typeof originPoint.x === "number" &&
        typeof originPoint.y === "number"
      ) {
        x = originPoint.x;
        y = originPoint.y;
      } else if (
        event &&
        typeof event.clientX === "number" &&
        (event.clientX || event.clientY)
      ) {
        x = event.clientX;
        y = event.clientY;
      } else if (
        event &&
        event.currentTarget &&
        event.currentTarget.getBoundingClientRect
      ) {
        const rect = event.currentTarget.getBoundingClientRect();
        x = rect.left + rect.width / 2;
        y = rect.top + rect.height / 2;
      } else if (this.$refs.themeToggleBtn) {
        const rect = this.$refs.themeToggleBtn.getBoundingClientRect();
        x = rect.left + rect.width / 2;
        y = rect.top + rect.height / 2;
      }
      const radius = Math.hypot(
        Math.max(x, window.innerWidth - x),
        Math.max(y, window.innerHeight - y)
      );
      const goingDark = nextTheme === "dark";
      const state = { transition: null, anim: null };
      const transition = document.startViewTransition(() => {
        const root = document.documentElement;
        // 切到夜间：新视图（夜间）在上层扩散；切回日间：旧视图（夜间）在上层收缩
        root.style.setProperty("--vt-old-z", goingDark ? "1" : "2");
        root.style.setProperty("--vt-new-z", goingDark ? "2" : "1");
        commit();
      });
      state.transition = transition;
      this._themeVT = state;
      transition.ready
        .then(() => {
          if (this._themeVT !== state) return;
          const origin = `${x}px ${y}px`;
          const keyframes = goingDark
            ? [
                { clipPath: `circle(0px at ${origin})` },
                { clipPath: `circle(${radius}px at ${origin})` },
              ]
            : [
                { clipPath: `circle(${radius}px at ${origin})` },
                { clipPath: `circle(0px at ${origin})` },
              ];
          state.anim = document.documentElement.animate(keyframes, {
            duration: 600,
            easing: "cubic-bezier(0.4, 0, 0.2, 1)",
            // 保持终态，避免过渡收尾瞬间旧快照回弹造成切回日间时闪黑
            fill: "both",
            pseudoElement: goingDark
              ? "::view-transition-new(root)"
              : "::view-transition-old(root)",
          });
        })
        .catch(() => {});
      const finish = () => {
        if (this._themeVT !== state) return;
        this._themeVT = null;
        // 清除本轮的填充动画，避免 fill 残留到下一次过渡同名的 old/new 伪元素上
        if (state.anim) {
          try {
            state.anim.cancel();
          } catch (e) {
            /* 动画可能已结束 */
          }
        }
        const queued = this._themeQueuedTarget;
        const queuedPoint = this._themeQueuedPoint;
        this._themeQueuedTarget = null;
        this._themeQueuedPoint = null;
        // 本轮结束后再执行排队中的切换，保证两段动画首尾相接、不被中断
        if (queued && queued !== this.theme) {
          this.toggleTheme(null, queuedPoint);
        }
      };
      transition.finished.then(finish).catch(finish);
    },
    handleThemeClickDuringTransition(event) {
      if (!this._themeVT) return;
      const target = this.$refs.themeToggleBtn;
      if (!target) return;
      const rect = target.getBoundingClientRect();
      const { clientX, clientY } = event;
      if (
        clientX < rect.left ||
        clientX > rect.right ||
        clientY < rect.top ||
        clientY > rect.bottom
      ) {
        return;
      }
      event.stopPropagation();
      event.preventDefault();
      this.toggleTheme(event);
    },
  };
})();

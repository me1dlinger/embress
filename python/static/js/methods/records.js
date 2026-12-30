(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsRecords = {
    async loadChangeRecords() {
      this.recordsLoading = true;

      try {
        if (this.selectedShow.show_name) {
          await this.loadShowRecords();
        } else {
          // 加载节目列表
          const data = await this.auth_fetch("/api/change-records");
          this.showsChangeList = data.shows || [];
          this.filteredShowsChangeList = [...this.showsChangeList];
          this.showsChangeList.forEach((show) => {
            if (show.types) {
              show.types = show.types.sort((a, b) => {
                const indexA = this.typeOrder.indexOf(a);
                const indexB = this.typeOrder.indexOf(b);
                return indexA - indexB;
              });
            }
          });
        }
      } catch (error) {
        if (error.status === 401) {
          this.isAuthenticated = false;
          localStorage.removeItem("access_key");
          this.authError = "未授权或密钥无效";
          this.showModalComponent(
            "error",
            "认证失败",
            "Access Key 无效或已过期，请重新登录。",
            "bi-lock"
          );
        } else {
          this.showModalComponent(
            "error",
            "请求失败",
            "请求失败: 网络错误",
            "bi-x-circle"
          );
        }
        this.showsChangeList = [];
        this.selectedShowRecords = [];
        this.filteredShowsChangeList = []; // 重置筛选列表
      } finally {
        this.recordsLoading = false;
      }
    },
    async selectShow(mediaType, showName) {
      this.selectedShow = {
        media_type: mediaType,
        show_name: showName,
      };
      await this.loadShowRecords();
    },
    async loadShowRecords() {
      this.recordsLoading = true;

      try {
        const data = await this.auth_fetch("/api/change-records/show", {
          method: "POST",
          body: JSON.stringify(this.selectedShow),
        });

        this.selectedShowRecords = data.records || [];
      } catch (error) {
        this.showModalComponent(
          "error",
          "加载失败",
          "加载节目记录失败",
          "bi-x-circle"
        );
        this.selectedShowRecords = [];
      } finally {
        this.recordsLoading = false;
      }
    },
    setTypeFilter(type) {
      this.selectedTypeFilter = type;
    },
    goBackToShows() {
      this.selectedShow = {
        media_type: null,
        show_name: null,
      };
      this.selectedShowRecords = [];
      this.selectedTypeFilter = "all";
      this.groupBy = "type";
      this.showSearchQuery = ""; // 清除搜索
      this.filteredShowsChangeList = [...this.showsChangeList]; // 重置筛选列表
      this.loadChangeRecords();
    },
    getTypeIcon(type) {
      const iconMap = {
        rename: "bi-file-earmark-text text-primary",
        move: "bi-folder-symlink text-info",
        dir_create: "bi-folder-plus text-warning",
        organize: "bi-magic text-info",
        subtitle_rename: "bi-card-text text-info",
        audio_rename: "bi-volume-up text-success",
        picture_rename: "bi-image text-warning",
        nfo_delete: "bi-trash text-danger",
        file_delete: "bi-trash text-danger",
        rollback: "bi-arrow-counterclockwise text-primary",
        move_rollback: "bi-arrow-counterclockwise text-info",
        dir_remove: "bi-folder-minus text-warning",
        subtitle_rollback: "bi-card-text text-info",
        audio_rollback: "bi-volume-up text-success",
        picture_rollback: "bi-image text-warning",
      };
      return iconMap[type] || "bi-file-earmark";
    },
    getTypeLabel(type) {
      const typeMap = {
        rename: "文件重命名",
        move: "移动文件",
        dir_create: "新建目录",
        organize: "智能整理",
        subtitle_rename: "字幕重命名",
        audio_rename: "音频重命名",
        picture_rename: "图片重命名",
        nfo_delete: "NFO删除",
        file_delete: "文件删除",
        rollback: "文件回滚",
        move_rollback: "移动回滚",
        dir_remove: "目录清理",
        subtitle_rollback: "字幕回滚",
        audio_rollback: "音频回滚",
        picture_rollback: "图片回滚",
      };
      return typeMap[type] || type;
    },
    filterShows() {
      if (!this.showSearchQuery) {
        this.filteredShowsChangeList = this.showsChangeList;
        return;
      }

      const query = this.showSearchQuery.toLowerCase();
      this.filteredShowsChangeList = this.showsChangeList.filter(
        (show) =>
          show.show_name.toLowerCase().includes(query) ||
          show.media_type.toLowerCase().includes(query)
      );
    },
    clearSearch() {
      this.showSearchQuery = "";
      this.filteredShowsChangeList = this.showsChangeList;
    },
  };
})();

(function () {
  window.Embress = window.Embress || {};

  window.Embress.methodsAi = {
    async showAiConfig() {
      this.showAiModal = true;
      await Promise.all([
        this.loadAiStatus(),
        this.loadAiProviders(),
        this.loadSystemStatus(),
      ]);
      await this.loadOrganizeData();
    },
    closeAiConfig() {
      this.showAiModal = false;
      this.newAiPath = "";
      this.customPlanError = "";
      this.customPlanMessage = "";
      this.customPlanItems = [];
      this.customPlanModel = "";
      this.customPlanDirectory = "";
      this.customPlanFilterAction = "all";
      this.customPlanFilterShow = "all";
      this.customApplyResult = null;
    },
    onCustomModelChange(payload) {
      if (!payload) return;
      this.customProviderId =
        payload.providerId === undefined || payload.providerId === null
          ? ""
          : payload.providerId;
      this.customModelId =
        payload.modelId === undefined || payload.modelId === null
          ? ""
          : payload.modelId;
    },
    appendCustomCommand(command) {
      const current = (this.customPrompt || "").replace(/\s+$/, "");
      this.customPrompt = current ? current + "\n" + command : command;
    },
    customPlanActionLabel(action) {
      const labels = { rename: "重命名", move: "移动", mkdir: "新建目录", delete: "删除" };
      return labels[action] || action;
    },
    customPlanActionIcon(action) {
      const icons = {
        rename: "bi-arrow-repeat",
        move: "bi-folder-symlink",
        mkdir: "bi-folder-plus",
        delete: "bi-trash",
      };
      return icons[action] || "bi-dot";
    },
    customPlanActionChipClass(action) {
      const classes = {
        rename: "chip-primary",
        move: "chip-info",
        mkdir: "chip-warning",
        delete: "chip-danger",
      };
      return classes[action] || "chip-outline";
    },
    customPlanTargetKey(item) {
      if (!item) return "";
      const basePath = (this.customPath || "")
        .trim()
        .replace(/\\/g, "/")
        .replace(/^\/+|\/+$/g, "");
      if (item.action === "rename") {
        const target = String(item.target || "").trim();
        if (!target) return "";
        const source = String(item.source || "").replace(/\\/g, "/");
        const dir = source.includes("/") ? source.slice(0, source.lastIndexOf("/")) : "";
        return [basePath, dir, target]
          .filter((part) => part)
          .join("/")
          .toLowerCase();
      }
      if (item.action === "move" || item.action === "mkdir") {
        const target = String(item.target || "")
          .trim()
          .replace(/\\/g, "/")
          .replace(/^\/+|\/+$/g, "");
        return target ? target.toLowerCase() : "";
      }
      return "";
    },
    customPlanItemError(item) {
      if (!item) return "无效条目";
      const target = String(item.target || "").trim();
      const badChar = /[<>:"|?*\x00-\x1f]/;
      if (item.action === "rename") {
        if (!target) return "请填写新文件名";
        if (target === item.name) return "新文件名与原文件名相同";
        if (
          target.includes("/") ||
          target.includes("\\") ||
          target === "." ||
          target === ".."
        ) {
          return "只能填写文件名，不能包含路径";
        }
        if (target.startsWith(".")) return "文件名不能以点开头";
        if (target.endsWith(" ") || target.endsWith(".")) return "文件名不能以空格或点结尾";
        if (badChar.test(target)) return "文件名包含非法字符";
      } else if (item.action === "move") {
        if (!target) return "请填写目标路径";
        if (target.startsWith("/") || target.startsWith("\\") || /^[A-Za-z]:/.test(target)) {
          return "请填写媒体库内的相对路径";
        }
        const parts = target.split("/").filter((part) => part.length);
        if (!parts.length || parts.some((part) => part === "." || part === "..")) {
          return "目标路径不能包含 . 或 ..";
        }
        if (parts.length < 2) return "目标路径需包含目录与文件名";
        if (target.endsWith("/")) return "目标路径不能以 / 结尾";
        if (badChar.test(target)) return "目标路径包含非法字符";
        const fileName = parts[parts.length - 1];
        if (fileName.startsWith(".")) return "目标文件名不能以点开头";
        if (fileName.endsWith(" ") || fileName.endsWith(".")) {
          return "目标文件名不能以空格或点结尾";
        }
      } else if (item.action === "mkdir") {
        if (!target) return "请填写要创建的目录路径";
        if (target.startsWith("/") || target.startsWith("\\") || /^[A-Za-z]:/.test(target)) {
          return "请填写媒体库内的相对路径";
        }
        if (target.endsWith("/")) return "目录路径不能以 / 结尾";
        const parts = target.split("/").filter((part) => part.length);
        if (!parts.length || parts.some((part) => part === "." || part === "..")) {
          return "目录路径不能包含 . 或 ..";
        }
        if (badChar.test(target)) return "目录路径包含非法字符";
      }

      if (["rename", "move", "mkdir"].includes(item.action)) {
        const key = this.customPlanTargetKey(item);
        if (key) {
          const duplicate = (this.customPlanItems || []).some(
            (other) =>
              other &&
              other !== item &&
              ["rename", "move", "mkdir"].includes(other.action) &&
              this.customPlanTargetKey(other) === key
          );
          if (duplicate) return "目标路径与其他条目重复";
        }
      }
      if (item.serverError) return item.serverError;
      return "";
    },
    customPlanItemInvalid(item) {
      return !!this.customPlanItemError(item);
    },
    clearCustomItemError(item) {
      if (!item) return;
      item.serverError = "";
      item.error = "";
      item.valid = true;
      if (item.action === "mkdir") item.exists = false;
    },
    removeCustomItem(item) {
      const index =
        typeof item === "number"
          ? item
          : (this.customPlanItems || []).findIndex(
              (x) => x && item && x._key === item._key
            );
      if (index < 0) return;
      this.customPlanItems.splice(index, 1);
      if (
        this.customPlanFilterAction !== "all" &&
        !this.customPlanFilterOptions.some(
          (opt) => opt.value === this.customPlanFilterAction
        )
      ) {
        this.customPlanFilterAction = "all";
      }
      if (
        this.customPlanFilterShow !== "all" &&
        !this.customPlanShowOptions.some((opt) => opt.value === this.customPlanFilterShow)
      ) {
        this.customPlanFilterShow = "all";
      }
    },
async generateCustomPlan() {
      const path = (this.customPath || "").trim();
      const instructions = (this.customPrompt || "").trim();
      this.customPlanError = "";
      this.customPlanMessage = "";
      this.customApplyResult = null;
      if (!instructions) {
        this.customPlanError = "请输入要执行的修改命令";
        return;
      }
      if (this.customPlanning) return;
      this.customPlanning = true;
      try {
        const data = await this.auth_fetch("/api/ai/custom/plan", {
          method: "POST",
          body: JSON.stringify({
            path,
            instructions,
            provider_id:
              this.customProviderId === "" ? null : this.customProviderId,
            model_id: this.customModelId === "" ? null : this.customModelId,
          }),
        });
        if (data.success) {
          const stamp = Date.now();
          this.customPlanItems = (data.items || []).map((item, idx) => ({
            ...item,
            show: item.show || "",
            serverError: item.error || "",
            _key: "custom-" + stamp + "-" + idx,
          }));
          this.customPlanModel = data.model || "";
          this.customPlanDirectory =
            data.directory === undefined || data.directory === null
              ? ""
              : data.directory;
          this.customPlanFilterAction = "all";
          this.customPlanFilterShow = "all";
          this.customPlanMessage = data.message || "";
          if (data.dropped) {
            const droppedMsg = `已忽略 ${data.dropped} 条无法匹配的 AI 建议。`;
            this.customPlanMessage = this.customPlanMessage
              ? this.customPlanMessage + " " + droppedMsg
              : droppedMsg;
          }
          if (data.skipped) {
            const skippedMsg = `已跳过 ${data.skipped} 条仅调整格式的无意义改名建议。`;
            this.customPlanMessage = this.customPlanMessage
              ? this.customPlanMessage + " " + skippedMsg
              : skippedMsg;
          }
          if (data.ignored_nfo) {
            const nfoMsg = `已忽略 ${data.ignored_nfo} 条与视频同名的 NFO 删除建议。`;
            this.customPlanMessage = this.customPlanMessage
              ? this.customPlanMessage + " " + nfoMsg
              : nfoMsg;
          }
        } else {
          this.customPlanItems = [];
          this.customPlanModel = "";
          this.customPlanError = data.message || "生成方案失败";
        }
      } catch (error) {
        this.customPlanItems = [];
        this.customPlanModel = "";
        if (error && error.status === 401) {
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
          this.customPlanError = "生成方案失败：网络错误";
        }
      } finally {
        this.customPlanning = false;
      }
    },
    async applyCustomPlan() {
      if (this.customApplying || !this.customPlanItems.length) return;
      if (this.customPlanInvalidCount > 0) {
        this.customPlanError = "请先修正标记为无效的条目";
        return;
      }
      this.customApplying = true;
      this.customPlanError = "";
      try {
        const payload = this.customPlanItems.map((item) => ({
          action: item.action,
          source: item.source,
          target: item.target || "",
          reason: item.reason || "",
        }));
        const data = await this.auth_fetch("/api/ai/custom/apply", {
          method: "POST",
          body: JSON.stringify({
            path: (this.customPath || "").trim(),
            items: payload,
          }),
        });
        if (data.success) {
          this.customApplyResult = data.result || null;
          this.customPlanItems = [];
          this.customPlanMessage = "";
          if (data.failed && data.failed.length) {
            this.customPlanError =
              `已执行 ${(data.result || {}).processed || 0} 项，` +
              `${data.failed.length} 项失败：${data.failed[0].error || ""}`;
          }
          await Promise.all([
            this.loadHistory(),
            this.loadSystemStatus(),
            this.loadChangeRecords(),
          ]);
        } else {
          this.customPlanError = data.message || "执行失败";
        }
      } catch (error) {
        if (error && error.status === 401) {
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
          this.customPlanError = "执行失败：网络错误";
        }
      } finally {
        this.customApplying = false;
      }
    },
    viewCustomApplyResult() {
      if (this.customApplyResult) {
        this.openScanDetail(this.customApplyResult);
      }
    },
    async loadAiStatus() {
      try {
        const [status, bindings] = await Promise.all([
          this.auth_fetch("/api/ai/status"),
          this.auth_fetch("/api/ai/bindings"),
        ]);
        this.aiStatus = status;
        this.aiBindings = bindings.bindings || [];
      } catch (error) {
        this.showError("加载 AI 配置失败", "AI");
      }
    },
    onAiBindingModelChange(payload) {
      if (!payload) return;
      this.newAiProviderId =
        payload.providerId === undefined || payload.providerId === null
          ? ""
          : payload.providerId;
      this.newAiModelId =
        payload.modelId === undefined || payload.modelId === null
          ? ""
          : payload.modelId;
    },
    async addAiBinding() {
      const path = this.newAiPath.trim();
      if (!path) return;
      this.aiLoading = true;
      try {
        const result = await this.auth_fetch("/api/ai/bindings", {
          method: "POST",
          body: JSON.stringify({
            path,
            provider_id:
              this.newAiProviderId === "" ? null : this.newAiProviderId,
            model_id: this.newAiModelId === "" ? null : this.newAiModelId,
          }),
        });
        if (result.success) {
          this.newAiPath = "";
          this.showSuccess(result.message || "绑定成功", "AI");
          await Promise.all([this.loadAiStatus(), this.loadSystemStatus()]);
        } else {
          this.showError(result.message || "绑定失败", "AI");
        }
      } catch (error) {
        this.showError("绑定失败：网络错误", "AI");
      } finally {
        this.aiLoading = false;
      }
    },
    async removeAiBinding(path) {
      this.aiLoading = true;
      try {
        const result = await this.auth_fetch("/api/ai/bindings", {
          method: "DELETE",
          body: JSON.stringify({ path }),
        });
        if (result.success) {
          this.showSuccess(result.message || "已解除绑定", "AI");
          await Promise.all([this.loadAiStatus(), this.loadSystemStatus()]);
        } else {
          this.showError(result.message || "解除失败", "AI");
        }
      } catch (error) {
        this.showError("解除失败：网络错误", "AI");
      } finally {
        this.aiLoading = false;
      }
    },
    bindingModelLabel(binding) {
      if (!binding) return "";
      let provider = null;
      if (binding.provider_id) {
        provider =
          this.aiProviders.find((p) => p.id === binding.provider_id) || null;
      } else {
        const enabled = this.aiProviders.filter((p) => p.enabled !== false);
        provider = enabled.find((p) => p.is_default) || enabled[0] || null;
      }
      let providerName = "默认供应商";
      if (binding.provider_id) {
        providerName = provider ? provider.name : "已删除的供应商";
      } else if (provider) {
        providerName = provider.name;
      }
      let modelName = binding.model || "";
      if (!modelName && provider) {
        const model = binding.model_id
          ? (provider.models || []).find((m) => m.id === binding.model_id)
          : null;
        modelName =
          (model && model.name) ||
          provider.model ||
          ((provider.models || [])[0] || {}).name ||
          "";
      }
      return providerName + " · " + (modelName || "默认模型");
    },
    async showProviderConfig() {
      this.showProviderModal = true;
      this.aiFetchResults = {};
      await Promise.all([this.loadAiProviders(), this.loadAiStatus()]);
    },
    closeProviderConfig() {
      this.showProviderModal = false;
      this.resetAiProviderForm();
      this.aiFetchResults = {};
      this.aiModelTestResults = {};
    },
    selectAiProvider(provider) {
      if (!provider) return;
      if (this.aiProviderEditing) this.resetAiProviderForm();
      this.cancelEditAiModel();
      this.aiProviderSelectedId = provider.id;
    },
    newAiProvider() {
      this.aiProviderEditing = true;
      this.cancelEditAiModel();
      this.aiProviderForm = {
        id: null,
        name: "",
        base_url: "",
        api_key: "",
        enabled: true,
        is_default: this.aiProviders.length === 0,
      };
    },
    editAiProvider(provider) {
      this.aiProviderEditing = true;
      this.cancelEditAiModel();
      this.aiProviderForm = {
        id: provider.id,
        name: provider.name,
        base_url: provider.base_url,
        api_key: "",
        enabled: provider.enabled,
        is_default: provider.is_default,
      };
    },
    resetAiProviderForm() {
      this.aiProviderEditing = false;
      this.aiProviderForm = {
        id: null,
        name: "",
        base_url: "",
        api_key: "",
        enabled: true,
        is_default: false,
      };
      this.aiModelEditingId = null;
      this.aiModelEditName = "";
    },
    startEditAiModel(model) {
      this.aiModelEditingId = model.id;
      this.aiModelEditName = model.name;
    },
    cancelEditAiModel() {
      this.aiModelEditingId = null;
      this.aiModelEditName = "";
    },
    async saveAiModelEdit(provider, model) {
      const name = (this.aiModelEditName || "").trim();
      if (!name) {
        this.showError("模型名称不能为空", "AI");
        return;
      }
      if (name === model.name) {
        this.cancelEditAiModel();
        return;
      }
      if (this.aiModelBusyKey) return;
      this.aiModelBusyKey = "edit:" + model.id;
      try {
        const result = await this.auth_fetch("/api/ai/providers/models", {
          method: "PUT",
          body: JSON.stringify({ id: model.id, name }),
        });
        if (result.success) {
          this.cancelEditAiModel();
          this.showSuccess(result.message || "模型已更新", "AI");
          await Promise.all([
            this.loadAiProviders(),
            this.loadAiStatus(),
            this.loadSystemStatus(),
          ]);
        } else {
          this.showError(result.message || "更新失败", "AI");
        }
      } catch (error) {
        this.showError("更新模型失败：网络错误", "AI");
      } finally {
        this.aiModelBusyKey = "";
      }
    },
    async loadAiProviders() {
      try {
        const data = await this.auth_fetch("/api/ai/providers");
        const providers = data.providers || [];
        const previousInputs = this.aiModelInputs || {};
        const nextInputs = {};
        providers.forEach((provider) => {
          nextInputs[provider.id] = previousInputs[provider.id] || "";
        });
        this.aiProviders = providers;
        this.aiModelInputs = nextInputs;
        const selectedExists = providers.some(
          (provider) => String(provider.id) === String(this.aiProviderSelectedId)
        );
        if (!selectedExists) {
          this.aiProviderSelectedId = providers.length ? providers[0].id : null;
          this.cancelEditAiModel();
        }
      } catch (error) {
        this.showError("加载供应商失败", "AI");
      }
    },
    async saveAiProvider() {
      if (!this.aiProviderForm.name || !this.aiProviderForm.base_url) return;
      this.aiSaving = true;
      try {
        const result = await this.auth_fetch("/api/ai/providers", {
          method: "POST",
          body: JSON.stringify(this.aiProviderForm),
        });
        if (result.success) {
          if (result.id) {
            this.aiProviderSelectedId = result.id;
          } else if (this.aiProviderForm.id) {
            this.aiProviderSelectedId = this.aiProviderForm.id;
          }
          this.showSuccess(result.message || "已保存", "AI");
          this.resetAiProviderForm();
          await Promise.all([
            this.loadAiProviders(),
            this.loadAiStatus(),
            this.loadSystemStatus(),
          ]);
        } else {
          this.showError(result.message || "保存失败", "AI");
        }
      } catch (error) {
        this.showError("保存失败：网络错误", "AI");
      } finally {
        this.aiSaving = false;
      }
    },
    async deleteAiProvider(provider) {
      if (this.aiSaving) return;
      const modelCount = (provider.models || []).length;
      const confirmed = await this.confirm({
        title: "删除供应商",
        message:
          `确定删除供应商「${provider.name}」` +
          (modelCount ? `及其 ${modelCount} 个模型` : "") +
          "吗？使用该供应商的目录绑定与智能整理配置将回退到默认模型。",
        danger: true,
      });
      if (!confirmed) return;
      this.aiSaving = true;
      try {
        const result = await this.auth_fetch("/api/ai/providers", {
          method: "DELETE",
          body: JSON.stringify({ id: provider.id }),
        });
        if (result.success) {
          if (this.aiProviderSelectedId === provider.id) {
            this.aiProviderSelectedId = null;
          }
          this.showSuccess(result.message || "已删除", "AI");
          await Promise.all([
            this.loadAiProviders(),
            this.loadAiStatus(),
            this.loadSystemStatus(),
          ]);
        } else {
          this.showError(result.message || "删除失败", "AI");
        }
      } catch (error) {
        this.showError("删除失败：网络错误", "AI");
      } finally {
        this.aiSaving = false;
      }
    },
    async setDefaultProvider(provider) {
      this.aiSaving = true;
      try {
        const result = await this.auth_fetch("/api/ai/providers", {
          method: "POST",
          body: JSON.stringify({
            id: provider.id,
            name: provider.name,
            base_url: provider.base_url,
            enabled: provider.enabled,
            is_default: true,
          }),
        });
        if (result.success) {
          this.showSuccess("已设为默认供应商", "AI");
          await Promise.all([
            this.loadAiProviders(),
            this.loadAiStatus(),
            this.loadSystemStatus(),
          ]);
        } else {
          this.showError(result.message || "设置失败", "AI");
        }
      } catch (error) {
        this.showError("设置失败：网络错误", "AI");
      } finally {
        this.aiSaving = false;
      }
    },
    async setDefaultAiModel(provider, model) {
      if (this.aiModelBusyKey || this.aiSaving) return;
      if (model && provider && model.name === provider.model) return;
      this.aiModelBusyKey = "default:" + model.id;
      try {
        const result = await this.auth_fetch("/api/ai/providers/models/default", {
          method: "POST",
          body: JSON.stringify({ id: model.id }),
        });
        if (result.success) {
          this.showSuccess(result.message || "已设为默认模型", "AI");
          await Promise.all([
            this.loadAiProviders(),
            this.loadAiStatus(),
            this.loadSystemStatus(),
          ]);
        } else {
          this.showError(result.message || "设置失败", "AI");
        }
      } catch (error) {
        this.showError("设置默认模型失败：网络错误", "AI");
      } finally {
        this.aiModelBusyKey = "";
      }
    },
    async addAiModel(provider) {
      const name = (this.aiModelInputs[provider.id] || "").trim();
      if (!name || this.aiModelBusyKey) return;
      const busyKey = "add:" + provider.id;
      this.aiModelBusyKey = busyKey;
      try {
        const result = await this.auth_fetch("/api/ai/providers/models", {
          method: "POST",
          body: JSON.stringify({ provider_id: provider.id, name }),
        });
        if (result.success) {
          this.$set(this.aiModelInputs, provider.id, "");
          this.showSuccess(result.message || "模型已添加", "AI");
          await Promise.all([
            this.loadAiProviders(),
            this.loadAiStatus(),
            this.loadSystemStatus(),
          ]);
        } else {
          this.showError(result.message || "添加失败", "AI");
        }
      } catch (error) {
        this.showError("添加模型失败：网络错误", "AI");
      } finally {
        this.aiModelBusyKey = "";
      }
    },
    async removeAiModel(provider, model) {
      if (this.aiModelBusyKey) return;
      const confirmed = await this.confirm({
        title: "移除模型",
        message: `确定从「${provider.name}」中移除模型「${model.name}」吗？使用该模型的绑定将回退到供应商默认模型。`,
        danger: true,
      });
      if (!confirmed) return;
      const busyKey = "del:" + model.id;
      this.aiModelBusyKey = busyKey;
      try {
        const result = await this.auth_fetch("/api/ai/providers/models", {
          method: "DELETE",
          body: JSON.stringify({ id: model.id }),
        });
        if (result.success) {
          this.showSuccess(result.message || "模型已删除", "AI");
          await Promise.all([
            this.loadAiProviders(),
            this.loadAiStatus(),
            this.loadSystemStatus(),
          ]);
        } else {
          this.showError(result.message || "删除失败", "AI");
        }
      } catch (error) {
        this.showError("删除模型失败：网络错误", "AI");
      } finally {
        this.aiModelBusyKey = "";
      }
    },
    async testAiModel(provider, model) {
      const key = provider.id + ":" + model.id;
      if (this.aiModelTestingKey) return;
      this.aiModelTestingKey = key;
      this.$set(this.aiModelTestResults, key, null);
      try {
        const result = await this.auth_fetch("/api/ai/providers/test", {
          method: "POST",
          body: JSON.stringify({
            id: provider.id,
            model_id: model.id,
            model: model.name,
          }),
        });
        this.$set(this.aiModelTestResults, key, {
          ok: !!result.success,
          message:
            result.message || (result.success ? "连接成功" : "连接失败"),
        });
      } catch (error) {
        this.$set(this.aiModelTestResults, key, {
          ok: false,
          message: "测试失败：网络错误",
        });
      } finally {
        this.aiModelTestingKey = "";
      }
    },
    async fetchAiModels(provider) {
      if (this.aiFetchingProviderId !== null) return;
      this.aiFetchingProviderId = provider.id;
      this.$set(this.aiFetchResults, provider.id, null);
      try {
        const result = await this.auth_fetch("/api/ai/providers/models/fetch", {
          method: "POST",
          body: JSON.stringify({ provider_id: provider.id }),
        });
        this.$set(this.aiFetchResults, provider.id, {
          ok: !!result.success,
          message: result.message || (result.success ? "已获取模型" : "获取失败"),
        });
        if (result.success) {
          await Promise.all([
            this.loadAiProviders(),
            this.loadAiStatus(),
            this.loadSystemStatus(),
          ]);
        }
      } catch (error) {
        const message = "获取模型失败：网络错误";
        this.$set(this.aiFetchResults, provider.id, { ok: false, message });
      } finally {
        this.aiFetchingProviderId = null;
      }
    },
  };
})();
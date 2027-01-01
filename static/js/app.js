(function () {
  'use strict';

  function clampProgress(raw) {
    var value = parseInt(raw, 10);
    if (isNaN(value)) return 0;
    return Math.max(0, Math.min(100, value));
  }

  function initStatusProgressSync(root) {
    var scope = root || document;
    var forms = scope.querySelectorAll('form');
    forms.forEach(function (form) {
      if (form.dataset.statusSyncReady === '1') return;
      var status = form.querySelector('select[name="status"]');
      var progress = form.querySelector('input[name="progress"]');
      if (!status || !progress) return;
      form.dataset.statusSyncReady = '1';

      var control = progress.closest('[data-progress-control]');
      var range = control ? control.querySelector('[data-progress-range]') : null;

      function setRange(value) {
        if (range) range.value = String(value);
      }

      function syncFromStatus() {
        var done = status.value === 'done';
        if (done) {
          progress.value = '100';
          setRange(100);
          progress.readOnly = true;
          if (control) control.classList.add('is-locked');
        } else {
          progress.readOnly = false;
          if (control) control.classList.remove('is-locked');
          setRange(clampProgress(progress.value));
        }
      }

      status.addEventListener('change', syncFromStatus);
      progress.addEventListener('input', function () {
        if (status.value === 'done') return;
        setRange(clampProgress(progress.value));
      });
      if (range) {
        range.addEventListener('input', function () {
          if (status.value === 'done') return;
          progress.value = range.value;
        });
      }
      syncFromStatus();
    });
  }

  function openDialog(dialog) {
    if (!dialog) return;
    if (typeof dialog.showModal === 'function') {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute('open', '');
    }
  }

  function bindDialogDismiss(dialog) {
    if (!dialog) return;
    dialog.addEventListener('click', function (event) {
      if (event.target === dialog || event.target.closest('[data-dialog-close]')) {
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
      }
    });
  }

  function fetchJson(url, options) {
    return fetch(url, options).then(function (response) {
      return response.json().catch(function () {
        return { ok: false, error: '请求失败（' + response.status + '）' };
      }).then(function (data) {
        if (!response.ok || !data.ok) {
          throw new Error(data.error || '请求失败（' + response.status + '）');
        }
        return data;
      });
    });
  }

  function activateDrawerTab(root, name) {
    root.querySelectorAll('[data-drawer-tab]').forEach(function (tab) {
      var active = tab.getAttribute('data-drawer-tab') === name;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-pressed', active ? 'true' : 'false');
    });
    root.querySelectorAll('[data-drawer-panel]').forEach(function (panel) {
      panel.hidden = panel.getAttribute('data-drawer-panel') !== name;
    });
  }

  function initDrawerTabs(root) {
    root.querySelectorAll('[data-drawer-tab]').forEach(function (tab) {
      if (tab.dataset.tabReady === '1') return;
      tab.dataset.tabReady = '1';
      tab.addEventListener('click', function () {
        activateDrawerTab(root, tab.getAttribute('data-drawer-tab'));
      });
    });
    root.querySelectorAll('[data-drawer-tab-jump]').forEach(function (button) {
      if (button.dataset.tabJumpReady === '1') return;
      button.dataset.tabJumpReady = '1';
      button.addEventListener('click', function () {
        activateDrawerTab(root, button.getAttribute('data-drawer-tab-jump'));
      });
    });
  }

  function draftKey(taskId) {
    return 'specialmgmt:task-draft:' + taskId;
  }

  function readDraft(taskId) {
    try {
      return window.localStorage.getItem(draftKey(taskId)) || '';
    } catch (error) {
      return '';
    }
  }

  function writeDraft(taskId, value) {
    try {
      if (value) window.localStorage.setItem(draftKey(taskId), value);
      else window.localStorage.removeItem(draftKey(taskId));
    } catch (error) {
      // localStorage may be unavailable; drafts are an enhancement only.
    }
  }

  function clockLabel() {
    var now = new Date();
    var hours = String(now.getHours()).padStart(2, '0');
    var minutes = String(now.getMinutes()).padStart(2, '0');
    return hours + ':' + minutes;
  }

  function clearDraft(form) {
    var taskId = form.getAttribute('data-task-id');
    writeDraft(taskId, '');
    var hint = form.querySelector('[data-draft-hint]');
    var clearButton = form.querySelector('[data-draft-clear]');
    if (hint) hint.hidden = true;
    if (clearButton) clearButton.hidden = true;
  }

  function initDraft(form) {
    if (form.dataset.draftReady === '1') return;
    form.dataset.draftReady = '1';
    var note = form.querySelector('[data-progress-note]');
    if (!note) return;
    var taskId = form.getAttribute('data-task-id');
    var hint = form.querySelector('[data-draft-hint]');
    var clearButton = form.querySelector('[data-draft-clear]');
    var saved = readDraft(taskId);
    var timer = null;

    if (saved && !note.value.trim()) {
      note.value = saved;
      if (hint) {
        hint.textContent = '已恢复未提交草稿';
        hint.hidden = false;
      }
      if (clearButton) clearButton.hidden = false;
    }

    note.addEventListener('input', function () {
      window.clearTimeout(timer);
      timer = window.setTimeout(function () {
        var value = note.value;
        writeDraft(taskId, value);
        if (value.trim()) {
          if (hint) {
            hint.textContent = '草稿已保存 ' + clockLabel();
            hint.hidden = false;
          }
          if (clearButton) clearButton.hidden = false;
        } else {
          if (hint) hint.hidden = true;
          if (clearButton) clearButton.hidden = true;
        }
      }, 300);
    });

    if (clearButton) {
      clearButton.addEventListener('click', function () {
        note.value = '';
        clearDraft(form);
        note.focus();
      });
    }
  }

  function showFormError(form, message) {
    if (!form) return;
    var error = form.querySelector('[data-progress-error]');
    if (!error) return;
    error.textContent = message || '';
    error.hidden = !message;
  }

  function showDrawerFeedback(root, message) {
    var feedback = root.querySelector('[data-progress-feedback]');
    if (!feedback) return;
    feedback.textContent = message || '';
    window.clearTimeout(feedback._timer);
    if (message) {
      feedback._timer = window.setTimeout(function () {
        feedback.textContent = '';
      }, 2800);
    }
  }

  function refreshProgressFeed(root) {
    var panel = root.querySelector('[data-progress-feed-root]');
    if (!panel) return;
    var entries = Array.prototype.slice.call(panel.querySelectorAll('[data-progress-entry]'));
    var counts = { all: entries.length, note: 0, changes: 0 };
    entries.forEach(function (entry) {
      if (entry.getAttribute('data-has-note') === '1') counts.note += 1;
      if (entry.getAttribute('data-has-changes') === '1') counts.changes += 1;
    });
    panel.querySelectorAll('[data-progress-count]').forEach(function (node) {
      var key = node.getAttribute('data-progress-count');
      node.textContent = String(counts[key] || 0);
    });
    var activeTab = panel.querySelector('[data-progress-filter].is-active');
    var key = activeTab ? activeTab.getAttribute('data-progress-filter') : 'all';
    var visible = 0;
    entries.forEach(function (entry) {
      var show = key === 'all'
        || (key === 'note' && entry.getAttribute('data-has-note') === '1')
        || (key === 'changes' && entry.getAttribute('data-has-changes') === '1');
      entry.hidden = !show;
      if (show) visible += 1;
    });
    panel.querySelectorAll('.progress-date-group').forEach(function (group) {
      var hasVisible = Array.prototype.some.call(
        group.querySelectorAll('[data-progress-entry]'),
        function (entry) { return !entry.hidden; }
      );
      group.hidden = !hasVisible;
    });
    var total = parseInt(panel.getAttribute('data-progress-total') || '0', 10);
    var filterBar = panel.querySelector('[data-progress-filter-bar]');
    if (filterBar) filterBar.hidden = total === 0;
    var initialEmpty = panel.querySelector('[data-progress-empty]');
    if (initialEmpty) initialEmpty.hidden = total !== 0;
    var filterEmpty = panel.querySelector('[data-progress-filter-empty]');
    if (filterEmpty) filterEmpty.hidden = !(total > 0 && visible === 0);
    var label = panel.querySelector('[data-progress-total-label]');
    if (label) label.textContent = '共 ' + total + ' 条';
    var tabCount = root.querySelector('[data-progress-total-tab]');
    if (tabCount) tabCount.textContent = String(total);
  }

  function updateProgressFeedState(root, data) {
    var panel = root.querySelector('[data-progress-feed-root]');
    if (!panel) return;
    if (typeof data.total_count !== 'undefined') panel.setAttribute('data-progress-total', String(data.total_count));
    if (typeof data.limit !== 'undefined') panel.setAttribute('data-progress-limit', String(data.limit));
    var feed = panel.querySelector('[data-progress-feed]');
    if (feed && typeof data.html === 'string') feed.innerHTML = data.html;
    var loadMore = panel.querySelector('[data-progress-load-more]');
    if (loadMore) {
      loadMore.hidden = !data.has_more;
      loadMore.disabled = false;
      loadMore.textContent = '加载更早进展';
    }
    var limitInput = root.querySelector('[data-progress-limit-input]');
    if (limitInput && typeof data.limit !== 'undefined') limitInput.value = String(data.limit);
    refreshProgressFeed(root);
  }

  function updateBackgroundTaskRow(data) {
    if (!data || !data.task_id) return;
    document.querySelectorAll('[data-task-row="' + data.task_id + '"]').forEach(function (row) {
      var status = row.querySelector('[data-row-status]');
      if (status && data.status) {
        status.className = 'stamp stamp--' + data.status;
        status.textContent = data.status_label || '';
      }
      var meter = row.querySelector('[data-row-meter]');
      if (meter && typeof data.progress !== 'undefined') meter.style.width = data.progress + '%';
      var progress = row.querySelector('[data-row-progress]');
      if (progress && typeof data.progress !== 'undefined') progress.textContent = data.progress + '%';
      var updated = row.querySelector('[data-row-updated]');
      if (updated && data.updated_at) updated.textContent = data.updated_at;
    });
  }

  function applyProgressSuccess(root, form, data, clearNote) {
    var summary = root.querySelector('[data-drawer-summary]');
    if (summary && data.summary_html) summary.outerHTML = data.summary_html;
    updateProgressFeedState(root, {
      html: data.feed_html,
      total_count: data.total_count,
      limit: data.limit,
      has_more: data.has_more
    });
    if (form) {
      root.querySelectorAll('form').forEach(function (targetForm) {
        var status = targetForm.querySelector('select[name="status"]');
        var progress = targetForm.querySelector('input[name="progress"]');
        if (!status || !progress) return;
        status.value = data.status;
        progress.value = String(data.progress);
        status.dispatchEvent(new Event('change', { bubbles: true }));
      });
      if (clearNote) {
        var note = form.querySelector('[data-progress-note]');
        if (note) note.value = '';
        clearDraft(form);
        resetProgressImageUploader(form);
      }
      showFormError(form, '');
    }
    updateBackgroundTaskRow(data);
    showDrawerFeedback(root, data.message || '进展已更新');
  }

  function submitProgressForm(form) {
    var drawer = document.getElementById('task-drawer');
    if (!drawer) return;
    var panel = drawer.querySelector('[data-progress-feed-root]');
    var submitButton = form.querySelector('[data-progress-submit]');
    showFormError(form, '');
    var body = new FormData(form);
    if (panel) body.set('limit', panel.getAttribute('data-progress-limit') || '8');
    if (submitButton) {
      submitButton.disabled = true;
      submitButton.textContent = '记录中…';
    }
    fetchJson(form.getAttribute('data-progress-submit-url') || form.action, {
      method: 'POST',
      body: body,
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest' }
    }).then(function (data) {
      applyProgressSuccess(drawer, form, data, true);
    }).catch(function (error) {
      showFormError(form, error.message || '提交失败，请重试');
    }).finally(function () {
      if (submitButton) {
        submitButton.disabled = false;
        submitButton.textContent = '记录进展';
      }
    });
  }

  function quickCompleteTask(root, button) {
    var drawer = document.getElementById('task-drawer');
    if (!drawer) return;
    var form = drawer.querySelector('[data-progress-form]');
    var panel = drawer.querySelector('[data-progress-feed-root]');
    if (!form) return;
    var body = new FormData();
    var csrf = form.querySelector('input[name="csrfmiddlewaretoken"]');
    var next = form.querySelector('input[name="next"]');
    if (csrf) body.set('csrfmiddlewaretoken', csrf.value);
    if (next) body.set('next', next.value);
    body.set('status', 'done');
    body.set('progress', '100');
    body.set('note', '');
    body.set('limit', panel ? (panel.getAttribute('data-progress-limit') || '8') : '8');
    button.disabled = true;
    fetchJson(form.getAttribute('data-progress-submit-url') || form.action, {
      method: 'POST',
      body: body,
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest' }
    }).then(function (data) {
      applyProgressSuccess(drawer, form, data, false);
    }).catch(function (error) {
      button.disabled = false;
      showFormError(form, error.message || '标记完成失败');
    });
  }

  function loadMoreProgress(root, button) {
    var panel = root.querySelector('[data-progress-feed-root]');
    if (!panel) return;
    var limit = parseInt(panel.getAttribute('data-progress-limit') || '8', 10) || 8;
    var nextLimit = Math.min(limit + 8, 100);
    button.disabled = true;
    button.textContent = '加载中…';
    fetchJson(panel.getAttribute('data-progress-feed-url') + '?limit=' + nextLimit, {
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest' }
    }).then(function (data) {
      updateProgressFeedState(root, data);
    }).catch(function () {
      button.disabled = false;
      button.textContent = '加载失败，点击重试';
    });
  }

  function submitReminderForm(form, submitter) {
    var dialog = document.getElementById('task-drawer');
    if (!dialog) return;
    var panel = dialog.querySelector('[data-reminder-panel]');
    var submitButtons = Array.prototype.slice.call(form.querySelectorAll('button[type="submit"]'));
    submitButtons.forEach(function (button) {
      button.disabled = true;
    });
    var body = new FormData(form);
    if (submitter && submitter.name) body.append(submitter.name, submitter.value);
    fetchJson(form.action, {
      method: 'POST',
      body: body,
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest' }
    }).then(function (data) {
      var currentPanel = dialog.querySelector('[data-reminder-panel]');
      if (!currentPanel) return;
      if (data.html) {
        currentPanel.outerHTML = data.html;
        var freshPanel = dialog.querySelector('[data-reminder-panel]');
        var feedback = freshPanel ? freshPanel.querySelector('[data-reminder-feedback]') : null;
        if (feedback) {
          feedback.textContent = data.message || '提醒已更新';
          feedback._timer = window.setTimeout(function () {
            feedback.textContent = '';
          }, 2600);
        }
      }
    }).catch(function (error) {
      var feedback = dialog.querySelector('[data-reminder-feedback]');
      if (feedback) {
        feedback.classList.add('is-error');
        feedback.textContent = error.message || '操作失败，请重试';
      } else {
        window.alert(error.message || '操作失败，请重试');
      }
      submitButtons.forEach(function (button) {
        button.disabled = false;
      });
    });
  }

  function updateWatchButtons(root, watching) {
    root.querySelectorAll('[data-watch-toggle]').forEach(function (button) {
      button.setAttribute('data-watching', watching ? '1' : '0');
      button.setAttribute('aria-pressed', watching ? 'true' : 'false');
      button.textContent = watching ? '已关注' : '关注';
    });
  }

  function toggleTaskWatch(button) {
    var drawer = document.getElementById('task-drawer');
    if (!drawer) return;
    var body = new FormData();
    var csrf = drawer.querySelector('input[name="csrfmiddlewaretoken"]');
    if (csrf) body.set('csrfmiddlewaretoken', csrf.value);
    button.disabled = true;
    fetchJson(button.getAttribute('data-watch-url'), {
      method: 'POST',
      body: body,
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest' }
    }).then(function (data) {
      updateWatchButtons(drawer, data.watching);
      var currentPanel = drawer.querySelector('[data-comments-panel]');
      if (currentPanel && data.html) {
        currentPanel.outerHTML = data.html;
        initImageUploaders(drawer.querySelector('[data-comments-panel]'));
      }
    }).catch(function () {
      // Keep the existing watch state when the request fails.
    }).finally(function () {
      button.disabled = false;
    });
  }

  function submitCommentForm(form) {
    var drawer = document.getElementById('task-drawer');
    if (!drawer || !form.closest('#task-drawer')) return;
    var error = form.querySelector('[data-comment-error]');
    if (error) {
      error.textContent = '';
      error.hidden = true;
    }
    var submitButton = form.querySelector('[data-comment-submit]');
    if (submitButton) {
      submitButton.disabled = true;
      submitButton.textContent = '发布中…';
    }
    fetchJson(form.action, {
      method: 'POST',
      body: new FormData(form),
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest' }
    }).then(function (data) {
      var currentPanel = drawer.querySelector('[data-comments-panel]');
      if (currentPanel && data.html) {
        currentPanel.outerHTML = data.html;
        initImageUploaders(drawer.querySelector('[data-comments-panel]'));
      }
      updateWatchButtons(drawer, data.watching);
    }).catch(function (err) {
      if (error) {
        error.textContent = err.message || '评论发布失败，请重试';
        error.hidden = false;
      }
      if (submitButton) {
        submitButton.disabled = false;
        submitButton.textContent = '发表评论';
      }
    });
  }

  function resetCommentReply(form) {
    var parent = form.querySelector('[data-comment-parent]');
    var bar = form.querySelector('[data-comment-reply-bar]');
    var label = form.querySelector('[data-comment-reply-label]');
    if (parent) parent.value = '';
    if (bar) bar.hidden = true;
    if (label) label.textContent = '';
  }

  function initCommentUi() {
    document.addEventListener('click', function (event) {
      var mention = event.target.closest('[data-mention-insert]');
      if (mention) {
        var form = mention.closest('form');
        if (form && (form.matches('[data-progress-form]') || form.matches('[data-comment-form]'))) {
          insertMention(form, mention.getAttribute('data-mention-token') || '');
        }
        return;
      }
      var reply = event.target.closest('[data-comment-reply]');
      if (reply) {
        var panel = reply.closest('[data-comments-panel]');
        if (!panel) return;
        var commentForm = panel.querySelector('[data-comment-form]');
        if (!commentForm) return;
        var parentInput = commentForm.querySelector('[data-comment-parent]');
        var replyBar = commentForm.querySelector('[data-comment-reply-bar]');
        var replyLabel = commentForm.querySelector('[data-comment-reply-label]');
        if (parentInput) parentInput.value = reply.getAttribute('data-comment-id') || '';
        if (replyLabel) {
          replyLabel.textContent = '回复 ' + (reply.getAttribute('data-comment-author') || '成员') + '：';
        }
        if (replyBar) replyBar.hidden = false;
        var input = commentForm.querySelector('[data-comment-input]');
        if (input) input.focus();
        return;
      }
      var cancel = event.target.closest('[data-comment-reply-cancel]');
      if (cancel) {
        var formToReset = cancel.closest('[data-comment-form]');
        if (formToReset) resetCommentReply(formToReset);
      }
    });
  }

  function insertMention(form, token) {
    var note = form.querySelector('[data-mention-input], [data-progress-note]');
    if (!note) return;
    var start = typeof note.selectionStart === 'number' ? note.selectionStart : note.value.length;
    var end = typeof note.selectionEnd === 'number' ? note.selectionEnd : start;
    var before = note.value.slice(0, start);
    var after = note.value.slice(end);
    var prefix = before && !/\s$/.test(before) ? ' ' : '';
    var inserted = prefix + token + ' ';
    note.value = before + inserted + after;
    var position = (before + inserted).length;
    note.focus();
    note.setSelectionRange(position, position);
    note.dispatchEvent(new Event('input', { bubbles: true }));
  }

  function toggleProgressNote(button) {
    var note = button.closest('[data-progress-note]');
    if (!note) return;
    var expanded = note.classList.toggle('is-expanded');
    button.setAttribute('aria-expanded', expanded ? 'true' : 'false');
    button.textContent = expanded ? '收起' : '展开全文';
  }

  function initTaskDrawer() {
    var dialog = document.getElementById('task-drawer');
    if (!dialog) return;
    var content = dialog.querySelector('[data-task-drawer-content]');
    if (!content) return;
    var loadingHtml = content.innerHTML;
    var requestId = 0;

    function hydrateDrawer() {
      initStatusProgressSync(content);
      initDrawerTabs(content);
      initImageUploaders(content);
      content.querySelectorAll('[data-progress-form]').forEach(initDraft);
      refreshProgressFeed(content);
      var focusTarget = content.querySelector('[data-progress-note], [data-drawer-close]');
      if (focusTarget) focusTarget.focus({ preventScroll: true });
    }

    function openDrawer(url) {
      var currentId = ++requestId;
      content.innerHTML = loadingHtml;
      openDialog(dialog);
      fetch(url, {
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      })
        .then(function (response) {
          if (!response.ok) throw new Error('HTTP ' + response.status);
          return response.text();
        })
        .then(function (html) {
          if (currentId !== requestId) return;
          content.innerHTML = html;
          hydrateDrawer();
        })
        .catch(function () {
          if (currentId !== requestId) return;
          content.innerHTML =
            '<div class="drawer-top">' +
              '<div class="drawer-kicker"><span class="tag tag--kind">任务</span></div>' +
              '<button type="button" class="drawer-close" data-drawer-close aria-label="关闭任务抽屉">' +
                '<svg class="icon" aria-hidden="true"><use href="#i-x"/></svg>' +
              '</button>' +
            '</div>' +
            '<div class="drawer-scroll"><p class="empty">任务加载失败，请关闭后重试，或打开完整任务页。</p></div>';
        });
    }

    document.addEventListener('click', function (event) {
      var trigger = event.target.closest('[data-task-drawer]');
      if (!trigger) return;
      if (trigger.tagName === 'TR' && event.target.closest('a, button, input, select, textarea, label')) {
        return;
      }
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
        return;
      }
      var url = trigger.getAttribute('data-drawer-url');
      if (!url) return;
      event.preventDefault();
      openDrawer(url);
    });

    dialog.addEventListener('click', function (event) {
      if (event.target === dialog || event.target.closest('[data-drawer-close]')) {
        if (typeof dialog.close === 'function') dialog.close();
        else dialog.removeAttribute('open');
        return;
      }
      var filter = event.target.closest('[data-progress-filter]');
      if (filter) {
        var panel = filter.closest('[data-progress-feed-root]');
        if (!panel) return;
        panel.querySelectorAll('[data-progress-filter]').forEach(function (button) {
          var active = button === filter;
          button.classList.toggle('is-active', active);
          button.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
        refreshProgressFeed(content);
        return;
      }
      var watchButton = event.target.closest('[data-watch-toggle]');
      if (watchButton) {
        toggleTaskWatch(watchButton);
        return;
      }
      var noteToggle = event.target.closest('[data-progress-note-toggle]');
      if (noteToggle) {
        toggleProgressNote(noteToggle);
        return;
      }
      var loadMore = event.target.closest('[data-progress-load-more]');
      if (loadMore) {
        loadMoreProgress(content, loadMore);
        return;
      }
      var quick = event.target.closest('[data-quick-complete]');
      if (quick) {
        quickCompleteTask(content, quick);
      }
    });

    dialog.addEventListener('submit', function (event) {
      var commentForm = event.target.closest('[data-comment-form]');
      if (commentForm && commentForm.closest('#task-drawer')) {
        event.preventDefault();
        submitCommentForm(commentForm);
        return;
      }
      var reminderForm = event.target.closest('[data-reminder-form]');
      if (reminderForm) {
        event.preventDefault();
        submitReminderForm(reminderForm, event.submitter || null);
        return;
      }
      var form = event.target.closest('[data-progress-form]');
      if (!form) return;
      event.preventDefault();
      submitProgressForm(form);
    });

    dialog.addEventListener('keydown', function (event) {
      var note = event.target.closest('[data-progress-note]');
      if (!note || event.key !== 'Enter' || !(event.ctrlKey || event.metaKey)) return;
      var form = note.closest('[data-progress-form]');
      if (!form) return;
      event.preventDefault();
      if (typeof form.requestSubmit === 'function') form.requestSubmit();
      else form.submit();
    });
  }

  function initAutoFilterForms() {
    var forms = document.querySelectorAll('form[data-auto-filter]');
    forms.forEach(function (form) {
      if (form.dataset.autoFilterReady === '1') return;
      form.dataset.autoFilterReady = '1';
      var timer = null;
      var composing = false;

      function submitNow() {
        window.clearTimeout(timer);
        form.querySelectorAll('input[name], select[name]').forEach(function (control) {
          if (control.type === 'checkbox' || control.type === 'radio') {
            if (!control.checked) control.disabled = true;
            return;
          }
          if (!String(control.value || '').trim()) control.disabled = true;
        });
        if (typeof form.requestSubmit === 'function') form.requestSubmit();
        else form.submit();
      }

      function scheduleSubmit() {
        window.clearTimeout(timer);
        timer = window.setTimeout(submitNow, 350);
      }

      form.querySelectorAll('select').forEach(function (select) {
        select.addEventListener('change', function () {
          window.clearTimeout(timer);
          submitNow();
        });
      });

      form.querySelectorAll('input[type="checkbox"], input[type="radio"]').forEach(function (input) {
        input.addEventListener('change', function () {
          window.clearTimeout(timer);
          submitNow();
        });
      });

      form.querySelectorAll('input[type="text"], input[type="search"], input[type="date"]').forEach(function (input) {
        input.addEventListener('compositionstart', function () {
          composing = true;
        });
        input.addEventListener('compositionend', function () {
          composing = false;
          scheduleSubmit();
        });
        input.addEventListener('input', function () {
          if (!composing) scheduleSubmit();
        });
        input.addEventListener('keydown', function (event) {
          if (event.key === 'Enter') {
            event.preventDefault();
            submitNow();
          }
        });
      });
    });
  }

  function initTimelineFilters() {
    var roots = document.querySelectorAll('[data-timeline-root]');
    roots.forEach(function (root) {
      if (root.dataset.timelineReady === '1') return;
      root.dataset.timelineReady = '1';
      var items = Array.prototype.slice.call(root.querySelectorAll('[data-timeline-item]'));
      var tabs = Array.prototype.slice.call(root.querySelectorAll('[data-timeline-filter]'));
      var empty = root.querySelector('[data-timeline-empty]');
      var counts = { all: items.length, progress: 0, change: 0, attachment: 0 };

      items.forEach(function (item) {
        var kind = item.getAttribute('data-timeline-kind');
        if (Object.prototype.hasOwnProperty.call(counts, kind)) counts[kind] += 1;
      });
      tabs.forEach(function (tab) {
        var key = tab.getAttribute('data-timeline-filter');
        var count = tab.querySelector('[data-timeline-count]');
        if (count) count.textContent = String(counts[key] || 0);
        tab.addEventListener('click', function () {
          var visible = 0;
          items.forEach(function (item) {
            var show = key === 'all' || item.getAttribute('data-timeline-kind') === key;
            item.hidden = !show;
            if (show) visible += 1;
          });
          tabs.forEach(function (other) {
            var active = other === tab;
            other.classList.toggle('is-active', active);
            other.setAttribute('aria-pressed', active ? 'true' : 'false');
          });
          if (empty) empty.hidden = visible !== 0;
        });
      });
    });
  }

  function initBoardView() {
    var board = document.querySelector('[data-board-root]');
    if (!board) return;
    var feedback = document.querySelector('[data-board-feedback]');
    var dragged = null;

    function showBoardError(message) {
      if (!feedback) {
        window.alert(message);
        return;
      }
      feedback.textContent = message || '';
      feedback.hidden = !message;
      if (message) {
        window.setTimeout(function () {
          feedback.hidden = true;
          feedback.textContent = '';
        }, 3200);
      }
    }

    function updateColumnState(column) {
      var cardsContainer = column.querySelector('[data-board-cards]');
      if (!cardsContainer) return;
      var count = cardsContainer.querySelectorAll('.board-card').length;
      var countNode = column.querySelector('[data-board-count]');
      if (countNode) countNode.textContent = String(count);
      var empty = cardsContainer.querySelector('.board-empty');
      if (count === 0 && !empty) {
        var note = document.createElement('p');
        note.className = 'board-empty';
        note.textContent = '暂无任务';
        cardsContainer.appendChild(note);
      } else if (count > 0 && empty) {
        empty.remove();
      }
    }

    function moveCard(card, targetColumn, newStatus) {
      var oldColumn = card.closest('[data-board-column]');
      var cardsContainer = targetColumn.querySelector('[data-board-cards]');
      if (!oldColumn || !cardsContainer) return;
      var currentProgress = parseInt(card.getAttribute('data-progress') || '0', 10) || 0;
      var progress = newStatus === 'done' ? 100 : currentProgress;
      var form = new FormData();
      var csrf = document.querySelector('input[name="csrfmiddlewaretoken"]');
      if (csrf) form.set('csrfmiddlewaretoken', csrf.value);
      form.set('status', newStatus);
      form.set('progress', String(progress));
      form.set('note', '');
      form.set('limit', '1');
      fetchJson(card.getAttribute('data-update-url'), {
        method: 'POST',
        body: form,
        credentials: 'same-origin',
        headers: { 'X-Requested-With': 'XMLHttpRequest' }
      }).then(function (data) {
        cardsContainer.appendChild(card);
        card.setAttribute('data-status', data.status);
        card.setAttribute('data-progress', String(data.progress));
        card.setAttribute('draggable', data.status === 'cancelled' ? 'false' : 'true');
        updateBackgroundTaskRow(data);
        updateColumnState(oldColumn);
        updateColumnState(targetColumn);
      }).catch(function (error) {
        showBoardError(error.message || '状态更新失败，请重试');
      });
    }

    board.addEventListener('dragstart', function (event) {
      var card = event.target.closest('.board-card');
      if (!card) return;
      if (card.getAttribute('draggable') !== 'true') {
        event.preventDefault();
        return;
      }
      dragged = card;
      card.classList.add('is-dragging');
      event.dataTransfer.effectAllowed = 'move';
      event.dataTransfer.setData('text/plain', card.getAttribute('data-board-task-id') || '');
    });

    board.addEventListener('dragend', function () {
      if (dragged) dragged.classList.remove('is-dragging');
      dragged = null;
      board.querySelectorAll('.board-column').forEach(function (column) {
        column.classList.remove('is-drag-over');
      });
    });

    board.addEventListener('dragover', function (event) {
      var column = event.target.closest('[data-board-column]');
      if (!column || !dragged) return;
      if (column.getAttribute('data-board-column') === dragged.getAttribute('data-status')) return;
      event.preventDefault();
      event.dataTransfer.dropEffect = 'move';
      board.querySelectorAll('.board-column').forEach(function (item) {
        item.classList.toggle('is-drag-over', item === column);
      });
    });

    board.addEventListener('drop', function (event) {
      var column = event.target.closest('[data-board-column]');
      if (!column || !dragged) return;
      event.preventDefault();
      board.querySelectorAll('.board-column').forEach(function (item) {
        item.classList.remove('is-drag-over');
      });
      var newStatus = column.getAttribute('data-board-column');
      if (newStatus === dragged.getAttribute('data-status')) return;
      var card = dragged;
      dragged = null;
      card.classList.remove('is-dragging');
      moveCard(card, column, newStatus);
    });
  }

  function resetProgressImageUploader(form) {
    if (!form) return;
    form.querySelectorAll('[data-image-uploader]').forEach(function (uploader) {
      if (typeof uploader._reset === 'function') uploader._reset();
    });
  }

  function initImageUploaders(root) {
    var scope = root || document;
    scope.querySelectorAll('[data-image-uploader]').forEach(function (uploader) {
      if (uploader.dataset.imageUploaderReady === '1') return;
      uploader.dataset.imageUploaderReady = '1';
      var input = uploader.querySelector('[data-image-input]');
      var previews = uploader.querySelector('[data-image-previews]');
      var error = uploader.querySelector('[data-image-error]');
      var maxImages = parseInt(uploader.getAttribute('data-max-images') || '6', 10) || 6;
      var files = [];

      function setError(message) {
        if (!error) return;
        error.textContent = message || '';
        error.hidden = !message;
      }

      function syncInput() {
        if (!input || typeof DataTransfer === 'undefined') return;
        var transfer = new DataTransfer();
        files.forEach(function (file) {
          transfer.items.add(file);
        });
        input.files = transfer.files;
      }

      function render() {
        if (!previews) return;
        previews.innerHTML = '';
        previews.hidden = files.length === 0;
        files.forEach(function (file, index) {
          var tile = document.createElement('div');
          tile.className = 'image-uploader__item';
          var image = document.createElement('img');
          var objectUrl = URL.createObjectURL(file);
          image.src = objectUrl;
          image.alt = file.name || '待上传图片';
          image.addEventListener('load', function () { URL.revokeObjectURL(objectUrl); });
          var remove = document.createElement('button');
          remove.type = 'button';
          remove.className = 'image-uploader__remove';
          remove.setAttribute('aria-label', '移除图片');
          remove.textContent = '×';
          remove.addEventListener('click', function () {
            files.splice(index, 1);
            syncInput();
            render();
          });
          tile.appendChild(image);
          tile.appendChild(remove);
          previews.appendChild(tile);
        });
      }

      function addFiles(fileList) {
        var incoming = Array.prototype.slice.call(fileList || []);
        if (!incoming.length) return;
        setError('');
        if (files.length + incoming.length > maxImages) {
          setError('最多上传 ' + maxImages + ' 张图片');
          incoming = incoming.slice(0, Math.max(0, maxImages - files.length));
        }
        incoming.forEach(function (file) {
          if (file.type === 'image/svg+xml' || (file.type && file.type.indexOf('image/') !== 0)) {
            setError('仅支持 JPG、PNG、WebP、GIF 图片');
            return;
          }
          if (file.size > 5 * 1024 * 1024) {
            setError('图片不能超过 5 MB');
            return;
          }
          var duplicate = files.some(function (existing) {
            return existing.name === file.name && existing.size === file.size && existing.lastModified === file.lastModified;
          });
          if (!duplicate) files.push(file);
        });
        syncInput();
        render();
      }

      if (input) {
        input.addEventListener('change', function () {
          if (input.files && input.files.length) addFiles(input.files);
        });
      }
      uploader.addEventListener('dragover', function (event) {
        event.preventDefault();
        uploader.classList.add('is-dragover');
      });
      uploader.addEventListener('dragleave', function () {
        uploader.classList.remove('is-dragover');
      });
      uploader.addEventListener('drop', function (event) {
        event.preventDefault();
        uploader.classList.remove('is-dragover');
        addFiles(event.dataTransfer.files);
      });
      var form = uploader.closest('form');
      if (form) {
        form.addEventListener('paste', function (event) {
          var pasted = event.clipboardData && event.clipboardData.files;
          if (pasted && pasted.length) {
            event.preventDefault();
            addFiles(pasted);
          }
        });
      }
      uploader._reset = function () {
        files = [];
        if (input) input.value = '';
        syncInput();
        render();
        setError('');
      };
    });
  }

  function initImageLightbox() {
    var dialog = document.getElementById('image-lightbox');
    if (!dialog || dialog.dataset.imageLightboxReady === '1') return;
    var image = dialog.querySelector('[data-lightbox-image]');
    var title = dialog.querySelector('[data-lightbox-title]');
    var count = dialog.querySelector('[data-lightbox-count]');
    var download = dialog.querySelector('[data-lightbox-download]');
    var prev = dialog.querySelector('[data-lightbox-prev]');
    var next = dialog.querySelector('[data-lightbox-next]');
    if (!image) return;
    dialog.dataset.imageLightboxReady = '1';
    var items = [];
    var index = 0;

    function render() {
      var anchor = items[index];
      if (!anchor) return;
      var href = anchor.getAttribute('href') || '';
      image.src = href;
      image.alt = anchor.getAttribute('data-preview-title') || '';
      if (title) title.textContent = anchor.getAttribute('data-preview-title') || '';
      if (download) download.href = anchor.getAttribute('data-download-url') || href;
      if (count) count.textContent = (index + 1) + ' / ' + items.length;
      if (prev) prev.hidden = items.length <= 1;
      if (next) next.hidden = items.length <= 1;
    }

    function showAt(position) {
      if (!items.length) return;
      index = (position + items.length) % items.length;
      render();
    }

    function collect(group) {
      var anchors = Array.prototype.slice.call(document.querySelectorAll('[data-image-preview]'));
      if (!group) return anchors;
      return anchors.filter(function (anchor) {
        return anchor.getAttribute('data-preview-group') === group;
      });
    }

    document.addEventListener('click', function (event) {
      var anchor = event.target.closest('[data-image-preview]');
      if (!anchor) return;
      if (anchor.closest('#image-lightbox')) return;
      event.preventDefault();
      var group = anchor.getAttribute('data-preview-group') || '';
      items = collect(group);
      var current = items.indexOf(anchor);
      if (current < 0) {
        items = [anchor];
        current = 0;
      }
      index = current;
      render();
      openDialog(dialog);
    });

    if (prev) prev.addEventListener('click', function () { showAt(index - 1); });
    if (next) next.addEventListener('click', function () { showAt(index + 1); });
    dialog.addEventListener('keydown', function (event) {
      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        showAt(index - 1);
      } else if (event.key === 'ArrowRight') {
        event.preventDefault();
        showAt(index + 1);
      }
    });
    bindDialogDismiss(dialog);
  }

  function initGoalDialogs() {
    var goalDialog = document.getElementById('goal-delete-dialog');
    if (goalDialog) {
      var goalForm = goalDialog.querySelector('form');
      document.addEventListener('click', function (event) {
        var trigger = event.target.closest('[data-goal-delete-open]');
        if (!trigger) return;
        var title = trigger.getAttribute('data-goal-title') || '';
        var action = trigger.getAttribute('data-goal-action') || '';
        var count = parseInt(trigger.getAttribute('data-subgoal-count') || '0', 10) || 0;
        if (goalForm) goalForm.setAttribute('action', action);
        goalDialog.querySelectorAll('[data-goal-delete-title]').forEach(function (node) {
          node.textContent = title;
        });
        goalDialog.querySelectorAll('[data-goal-delete-count]').forEach(function (node) {
          node.textContent = String(count);
        });
        var options = goalDialog.querySelector('[data-goal-delete-subgoals]');
        if (options) options.hidden = count === 0;
        goalDialog.querySelectorAll('input[name="subgoal_action"]').forEach(function (radio) {
          radio.checked = radio.value === 'keep';
          radio.disabled = count === 0;
        });
        openDialog(goalDialog);
      });
      bindDialogDismiss(goalDialog);
    }

    var subgoalDialog = document.getElementById('subgoal-delete-dialog');
    if (subgoalDialog) {
      var subgoalForm = subgoalDialog.querySelector('form');
      document.addEventListener('click', function (event) {
        var trigger = event.target.closest('[data-subgoal-delete-open]');
        if (!trigger) return;
        var title = trigger.getAttribute('data-subgoal-title') || '';
        var action = trigger.getAttribute('data-subgoal-action') || '';
        if (subgoalForm) subgoalForm.setAttribute('action', action);
        subgoalDialog.querySelectorAll('[data-subgoal-delete-title]').forEach(function (node) {
          node.textContent = title;
        });
        openDialog(subgoalDialog);
      });
      bindDialogDismiss(subgoalDialog);
    }
  }

  initStatusProgressSync(document);
  initTaskDrawer();
  initAutoFilterForms();
  initTimelineFilters();
  initCommentUi();
  initBoardView();
  initImageUploaders(document);
  initImageLightbox();
  initGoalDialogs();
})();

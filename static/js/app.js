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

  function initTaskDrawer() {
    var dialog = document.getElementById('task-drawer');
    if (!dialog) return;
    var content = dialog.querySelector('[data-task-drawer-content]');
    if (!content) return;
    var loadingHtml = content.innerHTML;
    var requestId = 0;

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
          initStatusProgressSync(content);
          var focusTarget = content.querySelector('.drawer-title-input, [data-drawer-close]');
          if (focusTarget) focusTarget.focus({ preventScroll: true });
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
      }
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
  initGoalDialogs();
})();

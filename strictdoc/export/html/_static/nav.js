// The sidebar (_shared/nav.jinja.html) collapses to its icons. The choice is
// kept in the browser; it is applied before the page is painted because this
// script runs where the sidebar is parsed.
(() => {
  const KEY = 'sdoc-nav-collapsed';
  const root = document.documentElement;
  const toggle = document.getElementById('nav-toggle');
  // The texts follow the language of the page (features/i18n).
  const sdocT = window.sdocT || ((text) => text);

  function read() {
    try {
      return localStorage.getItem(KEY) === '1';
    } catch (error) {
      return false;
    }
  }

  function write(collapsed) {
    try {
      localStorage.setItem(KEY, collapsed ? '1' : '0');
    } catch (error) {
      // No storage: the choice lasts until the next page.
    }
  }

  function apply(collapsed) {
    if (collapsed) {
      root.dataset.nav = 'collapsed';
    } else {
      delete root.dataset.nav;
    }
    if (toggle) {
      toggle.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
      toggle.title = collapsed
        ? sdocT('Expand the sidebar')
        : sdocT('Collapse the sidebar');
    }
  }

  apply(read());

  if (toggle) {
    toggle.addEventListener('click', () => {
      const collapsed = root.dataset.nav !== 'collapsed';
      apply(collapsed);
      write(collapsed);
    });
  }

  // The project picker of a server with several projects: the projects of
  // the user, the current one selected; choosing one opens it. In the desktop
  // application (data-project-picker-mode="desktop"), the options are the
  // projects of this computer; the choice goes to the server of the page,
  // which gives the address of the chosen project or the reason to stay.
  const picker = document.querySelector('[data-project-picker]');
  if (picker) {
    const isDesktop = picker.dataset.projectPickerMode === 'desktop';
    const notice = document.querySelector('[data-project-picker-notice]');
    let currentValue = '';
    const switchProject = (identifier) => {
      picker.disabled = true;
      notice.textContent = sdocT('Opening the project...');
      notice.hidden = false;
      const showRefusal = (text) => {
        notice.textContent = text;
        picker.value = currentValue;
        picker.disabled = false;
      };
      fetch(picker.dataset.switch, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({ identifier }),
      })
        .then((response) => response.json().catch(() => ({})))
        .then((answer) => {
          if (answer.url) {
            window.location.assign(answer.url);
          } else if (answer.refusal) {
            showRefusal(answer.refusal);
          } else {
            throw new Error('no answer');
          }
        })
        .catch(() => {
          showRefusal(
            sdocT(
              'The project could not be opened. Try again, or use the home screen.'
            )
          );
        });
    };
    if (isDesktop) {
      // The page may come back from the cache of the browser after the choice.
      window.addEventListener('pageshow', (event) => {
        if (!event.persisted) return;
        picker.disabled = false;
        picker.value = currentValue;
        notice.hidden = true;
      });
    }
    fetch(picker.dataset.src, { credentials: 'same-origin' })
      .then((response) => (response.ok ? response.json() : []))
      .then((projects) => {
        if (projects.length === 0) return;
        if (!projects.some((project) => project.current)) {
          const choose = document.createElement('option');
          choose.textContent = sdocT('Choose a project');
          choose.value = '';
          choose.selected = true;
          choose.disabled = true;
          picker.append(choose);
        }
        projects.forEach((project) => {
          const option = document.createElement('option');
          option.value = isDesktop ? project.identifier : project.url;
          if (isDesktop) {
            option.title = project.path;
            if (project.current) currentValue = option.value;
          }
          option.textContent = project.title;
          option.selected = project.current;
          picker.append(option);
        });
        picker.addEventListener('change', () => {
          if (isDesktop) {
            if (picker.value) switchProject(picker.value);
            return;
          }
          if (picker.value) window.location.assign(picker.value);
        });
        picker.closest('[data-project-picker-box]').hidden = false;
      })
      .catch(() => {
        // No list: the picker stays hidden, the Projects page still works.
      });
  }

  // A page of a server with several projects names its project (the meta tag
  // of base.jinja.html). The browser shares one cookie between its tabs, so
  // the server needs the project of the page to refuse a write that comes
  // from the page of another project. Every fetch carries it in a header; a
  // form that the browser sends itself carries it in its address. The server
  // answers 409 when the page is out of date, and saves nothing.
  const projectMeta = document.querySelector('meta[name="sdoc-project"]');
  const pageProject = projectMeta ? projectMeta.content : '';
  if (pageProject !== '') {
    const originalFetch = window.fetch;

    const showMismatch = (text) => {
      let notice = document.querySelector(
        '[data-testid="project-mismatch-notice"]'
      );
      if (notice === null) {
        notice = document.createElement('div');
        notice.setAttribute('data-testid', 'project-mismatch-notice');
        notice.setAttribute('role', 'alert');
        notice.style.cssText =
          'position:fixed;top:0;left:0;right:0;z-index:60;padding:8px 14px;' +
          'background:#fff8e1;color:#5f4b00;border-bottom:1px solid #c8c8c8;' +
          'font-size:13px;';
        document.body.appendChild(notice);
      }
      notice.textContent = text;
    };

    window.fetch = function (input, init) {
      const url = new URL(
        typeof input === 'string' ? input : input.url,
        window.location.href
      );
      let request = [input, init];
      if (url.origin === window.location.origin) {
        const headers = new Headers(
          init && init.headers
            ? init.headers
            : input instanceof Request
              ? input.headers
              : undefined
        );
        headers.set('X-Sdoc-Project', pageProject);
        request =
          input instanceof Request && !init
            ? [new Request(input, { headers }), undefined]
            : [input, Object.assign({}, init, { headers })];
      }
      return originalFetch(request[0], request[1]).then((response) => {
        if (
          response.status === 409 &&
          response.headers.get('X-Sdoc-Project-Mismatch') === '1'
        ) {
          // Turbo must not apply this answer: the page stays as it is.
          return response
            .clone()
            .text()
            .then((text) => {
              showMismatch(text);
              throw new DOMException(text, 'AbortError');
            });
        }
        return response;
      });
    };

    document.addEventListener(
      'submit',
      (event) => {
        const form = event.target;
        if (
          !(form instanceof HTMLFormElement) ||
          (form.getAttribute('method') || '').toLowerCase() !== 'post'
        ) {
          return;
        }
        const action = new URL(form.action, window.location.href);
        if (action.origin !== window.location.origin) return;
        action.searchParams.set('sdoc_project', pageProject);
        form.action = action.href;
      },
      true
    );
  }
})();

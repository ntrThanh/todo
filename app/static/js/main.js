// Initialize Lucide icons and GridStack on page load
document.addEventListener('DOMContentLoaded', () => {
    if (window.lucide) {
        window.lucide.createIcons();
    }
    initModularGridStack();
    initSidebarResizer();
});

// Re-initialize Lucide icons after HTMX content swap
document.addEventListener('htmx:afterSwap', () => {
    if (window.lucide) {
        window.lucide.createIcons();
    }
});

// Re-initialize Lucide icons after HTMX settle
document.addEventListener('htmx:afterSettle', () => {
    if (window.lucide) {
        window.lucide.createIcons();
    }
});

/* ==========================================================================
   SIDEBAR DRAG-TO-RESIZE ENGINE (Kéo mép để chỉnh độ rộng)
   ========================================================================== */
function initSidebarResizer() {
    const resizer = document.getElementById('sidebar-resizer');
    const sidebar = document.getElementById('app-sidebar');
    if (!resizer || !sidebar) return;

    let isResizing = false;
    let startX = 0;
    let startWidth = 0;

    resizer.addEventListener('mousedown', (e) => {
        isResizing = true;
        startX = e.clientX;
        startWidth = sidebar.getBoundingClientRect().width;
        document.body.style.cursor = 'col-resize';
        document.body.style.userSelect = 'none';
    });

    document.addEventListener('mousemove', (e) => {
        if (!isResizing) return;
        const delta = e.clientX - startX;
        let newWidth = startWidth + delta;
        // Limit between 200px and 480px
        newWidth = Math.max(200, Math.min(newWidth, 480));
        sidebar.style.width = newWidth + 'px';
        localStorage.setItem('sidebar_width', newWidth);
    });

    document.addEventListener('mouseup', () => {
        if (isResizing) {
            isResizing = false;
            document.body.style.cursor = '';
            document.body.style.userSelect = '';
        }
    });

    // Double click on resizer resets sidebar width to 270px
    resizer.addEventListener('dblclick', () => {
        sidebar.style.width = '270px';
        localStorage.setItem('sidebar_width', '270');
    });
}

/* ==========================================================================
   GRIDSTACK MODULAR DASHBOARD ENGINE (Kéo thả & Co giãn 5 Module)
   ========================================================================== */
let gridInstance = null;
const GRID_STORAGE_KEY = 'daily_todo_dashboard_grid_layout_v7';

function initModularGridStack() {
    const gridEl = document.querySelector('#dashboard-grid');
    if (!gridEl || typeof GridStack === 'undefined') return;

    try {
        gridInstance = GridStack.init({
            column: 12,
            minRow: 1,
            cellHeight: 80,
            animate: true,
            margin: 0, // Khoảng cách 20px đã được cố định hoàn hảo bằng CSS padding
            handle: '.grid-stack-handle',
            resizable: {
                handles: 'se, sw, s, e'
            },
            draggable: {
                handle: '.grid-stack-handle',
                scroll: false
            },
            disableOneColumnMode: true
        }, gridEl);

        const checkResponsiveMode = () => {
            const isMobileOrTablet = window.innerWidth < 1024;
            if (gridInstance) {
                gridInstance.setStatic(isMobileOrTablet);
            }
        };

        checkResponsiveMode();
        window.addEventListener('resize', checkResponsiveMode);

        // Restore saved layout if present
        const savedLayout = localStorage.getItem(GRID_STORAGE_KEY);
        if (savedLayout) {
            try {
                const parsed = JSON.parse(savedLayout);
                gridInstance.load(parsed, false);
                if (window.lucide) window.lucide.createIcons();
            } catch (e) {}
        }

        // Auto-save layout whenever user moves or resizes widgets (chỉ lưu trên desktop)
        gridInstance.on('change', () => {
            if (window.innerWidth < 1024) return;
            try {
                const serialized = gridInstance.save(false);
                localStorage.setItem(GRID_STORAGE_KEY, JSON.stringify(serialized));
            } catch (err) {
                console.warn('Failed to save dashboard layout to localStorage:', err);
            }
        });
    } catch (err) {
        console.error('Error initializing GridStack:', err);
    }
}

/**
 * Reset dashboard widgets back to their factory default positions and sizes.
 */
window.resetDashboardLayout = function() {
    try {
        localStorage.removeItem(GRID_STORAGE_KEY);
        localStorage.removeItem('daily_todo_dashboard_grid_layout_v5');
        localStorage.removeItem('daily_todo_dashboard_grid_layout_v4');
        localStorage.removeItem('daily_todo_dashboard_grid_layout_v3');
        localStorage.removeItem('daily_todo_dashboard_grid_layout_v2');
        localStorage.removeItem('daily_todo_dashboard_grid_layout_v1');
    } catch (err) {}
    window.location.reload();
};




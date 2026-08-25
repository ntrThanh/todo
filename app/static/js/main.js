// Initialize Lucide icons with retry logic for high reliability
function renderLucideIcons() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
        window.lucide.createIcons();
    } else {
        setTimeout(() => {
            if (window.lucide && typeof window.lucide.createIcons === 'function') {
                window.lucide.createIcons();
            }
        }, 150);
    }
}

// Page load event
document.addEventListener('DOMContentLoaded', () => {
    renderLucideIcons();
    initSidebarResizer();
    initSortableDashboard();
});

// Re-initialize after HTMX content swap & settle
document.addEventListener('htmx:afterSwap', () => {
    renderLucideIcons();
    initSortableDashboard();
});

document.addEventListener('htmx:afterSettle', () => {
    renderLucideIcons();
    initSortableDashboard();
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
   SMOOTH DRAG & DROP DASHBOARD ENGINE (SORTABLEJS)
   ========================================================================== */
const COLUMNS_ORDER_KEY = 'dashboard_priority_columns_order_v1';

function initSortableDashboard() {
    // Tự động dọn dẹp bộ nhớ đệm GridStack cũ (nếu có)
    ['v1', 'v2', 'v3', 'v4', 'v5', 'v6', 'v7'].forEach(v => {
        try { localStorage.removeItem('daily_todo_dashboard_grid_layout_' + v); } catch (e) {}
    });

    if (typeof Sortable === 'undefined') return;

    // 1. Reorderable Priority Columns (Kéo đổi vị trí 3 cột ưu tiên)
    const columnsContainer = document.getElementById('priority-columns-container');
    if (columnsContainer && !columnsContainer._sortableInitialized) {
        columnsContainer._sortableInitialized = true;

        // Khôi phục thứ tự cột đã lưu
        try {
            const savedOrder = localStorage.getItem(COLUMNS_ORDER_KEY);
            if (savedOrder) {
                const orderArr = JSON.parse(savedOrder);
                orderArr.forEach(colId => {
                    const colEl = columnsContainer.querySelector(`[data-col-id="${colId}"]`);
                    if (colEl) {
                        columnsContainer.appendChild(colEl);
                    }
                });
            }
        } catch (e) {
            console.warn('Failed to restore column order:', e);
        }

        // Khởi tạo Sortable trên thanh nắm đầu mỗi cột
        Sortable.create(columnsContainer, {
            handle: '.column-drag-handle',
            animation: 250,
            ghostClass: 'sortable-column-ghost',
            chosenClass: 'sortable-column-chosen',
            dragClass: 'sortable-column-drag',
            onEnd: function() {
                try {
                    const currentOrder = Array.from(columnsContainer.children)
                        .map(child => child.getAttribute('data-col-id'))
                        .filter(Boolean);
                    localStorage.setItem(COLUMNS_ORDER_KEY, JSON.stringify(currentOrder));
                } catch (e) {
                    console.warn('Failed to save column order:', e);
                }
            }
        });
    }

    // 2. Reorderable Tasks inside/between Priority Columns (Kéo thả việc giữa các cột)
    const taskListIds = ['high-task-list', 'medium-task-list', 'low-task-list'];
    taskListIds.forEach(listId => {
        const listEl = document.getElementById(listId);
        if (listEl && !listEl._sortableInitialized) {
            listEl._sortableInitialized = true;
            Sortable.create(listEl, {
                group: 'priority-tasks',
                animation: 200,
                filter: 'button, a, input, select, textarea, [role="button"]',
                preventOnFilter: false,
                ghostClass: 'task-drag-ghost',
                chosenClass: 'task-drag-chosen'
            });
        }
    });
}

/**
 * Khôi phục bố cục mặc định ban đầu
 */
window.resetDashboardLayout = function() {
    try {
        localStorage.removeItem(COLUMNS_ORDER_KEY);
    } catch (err) {}
    window.location.reload();
};





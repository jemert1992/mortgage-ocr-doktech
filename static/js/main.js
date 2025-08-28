/**
 * DOKTECH 2.0 - Main JavaScript Module
 * Common utilities and functions for the application
 */

// Global application object
window.DOKTECH = window.DOKTECH || {};

(function() {
    'use strict';

    // Application configuration
    const config = {
        apiBaseUrl: window.location.origin,
        maxFileSize: 100 * 1024 * 1024, // 100MB
        allowedFileTypes: ['pdf', 'png', 'jpg', 'jpeg', 'gif', 'tiff', 'bmp'],
        refreshInterval: 30000, // 30 seconds
        autoSaveInterval: 120000 // 2 minutes
    };

    // Utility functions
    const utils = {
        /**
         * Format file size in human-readable format
         * @param {number} bytes - File size in bytes
         * @returns {string} Formatted size string
         */
        formatFileSize: function(bytes) {
            if (bytes === 0) return '0 Bytes';
            const k = 1024;
            const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
            const i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
        },

        /**
         * Format date in relative time
         * @param {Date} date - Date to format
         * @returns {string} Relative time string
         */
        formatRelativeTime: function(date) {
            const now = new Date();
            const diffMs = now - date;
            const diffSecs = Math.floor(diffMs / 1000);
            const diffMins = Math.floor(diffSecs / 60);
            const diffHours = Math.floor(diffMins / 60);
            const diffDays = Math.floor(diffHours / 24);

            if (diffSecs < 60) return 'Just now';
            if (diffMins < 60) return `${diffMins} min${diffMins !== 1 ? 's' : ''} ago`;
            if (diffHours < 24) return `${diffHours} hour${diffHours !== 1 ? 's' : ''} ago`;
            if (diffDays < 7) return `${diffDays} day${diffDays !== 1 ? 's' : ''} ago`;
            return date.toLocaleDateString();
        },

        /**
         * Sanitize HTML to prevent XSS
         * @param {string} str - String to sanitize
         * @returns {string} Sanitized string
         */
        sanitizeHtml: function(str) {
            const temp = document.createElement('div');
            temp.textContent = str;
            return temp.innerHTML;
        },

        /**
         * Debounce function calls
         * @param {Function} func - Function to debounce
         * @param {number} wait - Wait time in milliseconds
         * @returns {Function} Debounced function
         */
        debounce: function(func, wait) {
            let timeout;
            return function executedFunction(...args) {
                const later = () => {
                    clearTimeout(timeout);
                    func(...args);
                };
                clearTimeout(timeout);
                timeout = setTimeout(later, wait);
            };
        },

        /**
         * Generate random ID
         * @returns {string} Random ID
         */
        generateId: function() {
            return Date.now().toString(36) + Math.random().toString(36).substr(2);
        },

        /**
         * Check if file type is allowed
         * @param {string} filename - Filename to check
         * @returns {boolean} True if allowed
         */
        isAllowedFileType: function(filename) {
            const extension = filename.split('.').pop().toLowerCase();
            return config.allowedFileTypes.includes(extension);
        },

        /**
         * Get file extension from filename
         * @param {string} filename - Filename
         * @returns {string} File extension
         */
        getFileExtension: function(filename) {
            return filename.split('.').pop().toLowerCase();
        },

        /**
         * Copy text to clipboard
         * @param {string} text - Text to copy
         * @returns {Promise} Copy result
         */
        copyToClipboard: async function(text) {
            try {
                await navigator.clipboard.writeText(text);
                return true;
            } catch (err) {
                // Fallback for older browsers
                const textArea = document.createElement('textarea');
                textArea.value = text;
                document.body.appendChild(textArea);
                textArea.select();
                const result = document.execCommand('copy');
                document.body.removeChild(textArea);
                return result;
            }
        }
    };

    // Notification system
    const notifications = {
        /**
         * Show notification
         * @param {string} message - Notification message
         * @param {string} type - Notification type (success, info, warning, danger)
         * @param {number} duration - Duration in milliseconds (0 = permanent)
         */
        show: function(message, type = 'info', duration = 5000) {
            const notification = this.create(message, type);
            document.body.appendChild(notification);

            // Animate in
            setTimeout(() => {
                notification.classList.add('show');
            }, 100);

            // Auto-remove
            if (duration > 0) {
                setTimeout(() => {
                    this.remove(notification);
                }, duration);
            }

            return notification;
        },

        /**
         * Create notification element
         * @param {string} message - Message text
         * @param {string} type - Notification type
         * @returns {HTMLElement} Notification element
         */
        create: function(message, type) {
            const notification = document.createElement('div');
            notification.className = `alert alert-${type} alert-dismissible fade position-fixed`;
            notification.style.cssText = `
                top: 20px;
                right: 20px;
                z-index: 9999;
                min-width: 300px;
                max-width: 400px;
            `;
            
            const iconMap = {
                success: 'check-circle',
                info: 'info',
                warning: 'alert-triangle',
                danger: 'alert-circle'
            };

            notification.innerHTML = `
                <i data-feather="${iconMap[type] || 'info'}" class="me-2"></i>
                ${utils.sanitizeHtml(message)}
                <button type="button" class="btn-close" onclick="DOKTECH.notifications.remove(this.parentElement)"></button>
            `;

            // Initialize feather icons
            feather.replace(notification);

            return notification;
        },

        /**
         * Remove notification
         * @param {HTMLElement} notification - Notification element to remove
         */
        remove: function(notification) {
            notification.classList.remove('show');
            setTimeout(() => {
                if (notification.parentNode) {
                    notification.parentNode.removeChild(notification);
                }
            }, 150);
        },

        /**
         * Show success notification
         * @param {string} message - Success message
         */
        success: function(message) {
            return this.show(message, 'success');
        },

        /**
         * Show error notification
         * @param {string} message - Error message
         */
        error: function(message) {
            return this.show(message, 'danger');
        },

        /**
         * Show warning notification
         * @param {string} message - Warning message
         */
        warning: function(message) {
            return this.show(message, 'warning');
        },

        /**
         * Show info notification
         * @param {string} message - Info message
         */
        info: function(message) {
            return this.show(message, 'info');
        }
    };

    // Loading state management
    const loading = {
        /**
         * Show loading overlay on element
         * @param {HTMLElement} element - Element to show loading on
         * @param {string} message - Loading message
         */
        show: function(element, message = 'Loading...') {
            const overlay = document.createElement('div');
            overlay.className = 'loading-overlay';
            overlay.innerHTML = `
                <div class="loading-content">
                    <div class="spinner-border text-primary mb-2" role="status"></div>
                    <div>${utils.sanitizeHtml(message)}</div>
                </div>
            `;
            
            element.style.position = 'relative';
            element.appendChild(overlay);
            
            return overlay;
        },

        /**
         * Hide loading overlay
         * @param {HTMLElement} element - Element to hide loading from
         */
        hide: function(element) {
            const overlay = element.querySelector('.loading-overlay');
            if (overlay) {
                overlay.remove();
            }
        }
    };

    // Form utilities
    const forms = {
        /**
         * Serialize form data to object
         * @param {HTMLFormElement} form - Form element
         * @returns {Object} Form data object
         */
        serialize: function(form) {
            const formData = new FormData(form);
            const data = {};
            
            for (let [key, value] of formData.entries()) {
                if (data[key]) {
                    if (Array.isArray(data[key])) {
                        data[key].push(value);
                    } else {
                        data[key] = [data[key], value];
                    }
                } else {
                    data[key] = value;
                }
            }
            
            return data;
        },

        /**
         * Validate email address
         * @param {string} email - Email to validate
         * @returns {boolean} True if valid
         */
        isValidEmail: function(email) {
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
            return emailRegex.test(email);
        },

        /**
         * Calculate password strength
         * @param {string} password - Password to check
         * @returns {Object} Strength score and color
         */
        calculatePasswordStrength: function(password) {
            let score = 0;
            let color = 'danger';

            if (password.length >= 8) score += 25;
            if (password.length >= 12) score += 25;
            if (/[a-z]/.test(password)) score += 12.5;
            if (/[A-Z]/.test(password)) score += 12.5;
            if (/[0-9]/.test(password)) score += 12.5;
            if (/[^A-Za-z0-9]/.test(password)) score += 12.5;

            if (score >= 75) color = 'success';
            else if (score >= 50) color = 'warning';
            else if (score >= 25) color = 'info';

            return { score, color, percentage: score };
        }
    };

    // API utilities
    const api = {
        /**
         * Make API request with error handling
         * @param {string} url - API endpoint
         * @param {Object} options - Request options
         * @returns {Promise} API response
         */
        request: async function(url, options = {}) {
            const defaultOptions = {
                method: 'GET',
                headers: {
                    'Content-Type': 'application/json',
                },
                ...options
            };

            try {
                const response = await fetch(url, defaultOptions);
                
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
                }
                
                const contentType = response.headers.get('content-type');
                if (contentType && contentType.includes('application/json')) {
                    return await response.json();
                } else {
                    return await response.text();
                }
            } catch (error) {
                console.error('API request failed:', error);
                throw error;
            }
        },

        /**
         * GET request
         * @param {string} url - API endpoint
         * @returns {Promise} API response
         */
        get: function(url) {
            return this.request(url);
        },

        /**
         * POST request
         * @param {string} url - API endpoint
         * @param {Object} data - Request data
         * @returns {Promise} API response
         */
        post: function(url, data) {
            return this.request(url, {
                method: 'POST',
                body: JSON.stringify(data)
            });
        },

        /**
         * PUT request
         * @param {string} url - API endpoint
         * @param {Object} data - Request data
         * @returns {Promise} API response
         */
        put: function(url, data) {
            return this.request(url, {
                method: 'PUT',
                body: JSON.stringify(data)
            });
        },

        /**
         * DELETE request
         * @param {string} url - API endpoint
         * @returns {Promise} API response
         */
        delete: function(url) {
            return this.request(url, {
                method: 'DELETE'
            });
        }
    };

    // Local storage utilities
    const storage = {
        /**
         * Set item in local storage with expiration
         * @param {string} key - Storage key
         * @param {any} value - Value to store
         * @param {number} ttl - Time to live in milliseconds
         */
        set: function(key, value, ttl = null) {
            const item = {
                value: value,
                timestamp: Date.now(),
                ttl: ttl
            };
            localStorage.setItem(key, JSON.stringify(item));
        },

        /**
         * Get item from local storage
         * @param {string} key - Storage key
         * @returns {any} Stored value or null
         */
        get: function(key) {
            try {
                const item = JSON.parse(localStorage.getItem(key));
                if (!item) return null;

                // Check expiration
                if (item.ttl && Date.now() - item.timestamp > item.ttl) {
                    localStorage.removeItem(key);
                    return null;
                }

                return item.value;
            } catch (error) {
                console.error('Storage get error:', error);
                return null;
            }
        },

        /**
         * Remove item from local storage
         * @param {string} key - Storage key
         */
        remove: function(key) {
            localStorage.removeItem(key);
        },

        /**
         * Clear all items from local storage
         */
        clear: function() {
            localStorage.clear();
        }
    };

    // Global functions for pending tasks count
    function updatePendingTasksCount() {
        const badge = document.getElementById('pending-tasks-count');
        if (badge) {
            api.get('/api/validation/pending-count')
                .then(data => {
                    badge.textContent = data.count || 0;
                    badge.style.display = data.count > 0 ? 'inline' : 'none';
                })
                .catch(error => {
                    console.error('Failed to update pending tasks count:', error);
                });
        }
    }

    // Initialize application
    function init() {
        console.log('DOKTECH 2.0 JavaScript initialized');

        // Initialize tooltips
        const tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
        tooltipTriggerList.map(function (tooltipTriggerEl) {
            return new bootstrap.Tooltip(tooltipTriggerEl);
        });

        // Initialize popovers
        const popoverTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="popover"]'));
        popoverTriggerList.map(function (popoverTriggerEl) {
            return new bootstrap.Popover(popoverTriggerEl);
        });

        // Global error handler
        window.addEventListener('error', function(e) {
            console.error('Global error:', e.error);
        });

        // Handle unhandled promise rejections
        window.addEventListener('unhandledrejection', function(e) {
            console.error('Unhandled promise rejection:', e.reason);
        });

        // Auto-refresh functionality for specific pages
        if (window.location.pathname.includes('/validation') || 
            window.location.pathname === '/') {
            setInterval(updatePendingTasksCount, config.refreshInterval);
        }
    }

    // Export public API
    window.DOKTECH = {
        config: config,
        utils: utils,
        notifications: notifications,
        loading: loading,
        forms: forms,
        api: api,
        storage: storage,
        updatePendingTasksCount: updatePendingTasksCount,
        init: init
    };

    // Auto-initialize when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

})();

// Legacy global functions for backward compatibility
function showAlert(message, type) {
    DOKTECH.notifications.show(message, type);
}

function formatFileSize(bytes) {
    return DOKTECH.utils.formatFileSize(bytes);
}

function updatePendingTasksCount() {
    return DOKTECH.updatePendingTasksCount();
}

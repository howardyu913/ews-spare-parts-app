/**
 * EWS Spare Parts Tracking - JavaScript
 */

document.addEventListener('DOMContentLoaded', function() {
    // Auto-dismiss alerts after 5 seconds
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(function(alert) {
        setTimeout(function() {
            const closeBtn = alert.querySelector('.btn-close');
            if (closeBtn) {
                closeBtn.click();
            }
        }, 5000);
    });

    // Confirm before dangerous actions
    const dangerButtons = document.querySelectorAll('[data-confirm]');
    dangerButtons.forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            const message = this.getAttribute('data-confirm') || 'Are you sure?';
            if (!confirm(message)) {
                e.preventDefault();
            }
        });
    });

    // File input validation
    const fileInputs = document.querySelectorAll('input[type="file"]');
    fileInputs.forEach(function(input) {
        input.addEventListener('change', function() {
            const file = this.files[0];
            if (file) {
                const allowedTypes = ['.xlsx', '.xls'];
                const fileExt = '.' + file.name.split('.').pop().toLowerCase();
                
                if (!allowedTypes.includes(fileExt)) {
                    alert('Please upload a valid Excel file (.xlsx or .xls)');
                    this.value = '';
                    return;
                }
                
                // Show file name
                const label = this.nextElementSibling;
                if (label && label.classList.contains('custom-file-label')) {
                    label.textContent = file.name;
                }
            }
        });
    });

    // Order card hover effect
    const orderCards = document.querySelectorAll('.order-card');
    orderCards.forEach(function(card) {
        card.addEventListener('mouseenter', function() {
            this.style.transform = 'translateY(-5px)';
        });
        card.addEventListener('mouseleave', function() {
            this.style.transform = 'translateY(0)';
        });
    });

    // Status update confirmation
    const statusUpdateForms = document.querySelectorAll('form[action*="update_status"]');
    statusUpdateForms.forEach(function(form) {
        form.addEventListener('submit', function(e) {
            const statusInput = this.querySelector('input[name="status"]');
            if (statusInput) {
                const newStatus = statusInput.value;
                if (!confirm(`Are you sure you want to update the order status to "${newStatus}"?`)) {
                    e.preventDefault();
                }
            }
        });
    });

    // Dashboard search/filter (if search input exists)
    const searchInput = document.getElementById('orderSearch');
    if (searchInput) {
        searchInput.addEventListener('input', function() {
            const searchTerm = this.value.toLowerCase();
            const orderCards = document.querySelectorAll('.order-card');
            
            orderCards.forEach(function(card) {
                const piNumber = card.querySelector('.card-header span').textContent.toLowerCase();
                const country = card.querySelector('.badge').textContent.toLowerCase();
                const status = card.querySelector('h6').textContent.toLowerCase();
                
                if (piNumber.includes(searchTerm) || 
                    country.includes(searchTerm) || 
                    status.includes(searchTerm)) {
                    card.style.display = '';
                } else {
                    card.style.display = 'none';
                }
            });
        });
    }

    // Auto-refresh dashboard every 60 seconds
    const isDashboard = document.querySelector('.dashboard-page');
    if (isDashboard) {
        setInterval(function() {
            // Only refresh if user is not interacting with the page
            if (!document.hidden) {
                fetch(window.location.href)
                    .then(response => response.text())
                    .then(html => {
                        // Update order cards if content changed
                        const parser = new DOMParser();
                        const newDoc = parser.parseFromString(html, 'text/html');
                        const newCards = newDoc.querySelector('.row.g-4');
                        const currentCards = document.querySelector('.row.g-4');
                        
                        if (newCards && currentCards && newCards.innerHTML !== currentCards.innerHTML) {
                            currentCards.innerHTML = newCards.innerHTML;
                            console.log('Dashboard updated with new data');
                        }
                    })
                    .catch(error => console.log('Auto-refresh failed:', error));
            }
        }, 60000); // 60 seconds
    }

    // Print functionality
    const printButtons = document.querySelectorAll('[data-print]');
    printButtons.forEach(function(btn) {
        btn.addEventListener('click', function() {
            window.print();
        });
    });

    // Smooth scroll to sections
    const scrollLinks = document.querySelectorAll('a[href^="#"]');
    scrollLinks.forEach(function(link) {
        link.addEventListener('click', function(e) {
            e.preventDefault();
            const target = document.querySelector(this.getAttribute('href'));
            if (target) {
                target.scrollIntoView({ behavior: 'smooth' });
            }
        });
    });

    console.log('EWS Spare Parts Tracking APP loaded successfully!');
});

// Utility functions
const EWSApp = {
    // Format currency
    formatCurrency: function(amount) {
        return new Intl.NumberFormat('en-US', {
            style: 'currency',
            currency: 'USD'
        }).format(amount);
    },

    // Format date
    formatDate: function(dateString) {
        const date = new Date(dateString);
        return date.toLocaleDateString('en-US', {
            year: 'numeric',
            month: 'short',
            day: 'numeric'
        });
    },

    // Calculate days between dates
    daysBetween: function(date1, date2) {
        const oneDay = 24 * 60 * 60 * 1000;
        const firstDate = new Date(date1);
        const secondDate = new Date(date2);
        return Math.round(Math.abs((firstDate - secondDate) / oneDay));
    },

    // Show notification
    showNotification: function(message, type = 'info') {
        const alertDiv = document.createElement('div');
        alertDiv.className = `alert alert-${type} alert-dismissible fade show position-fixed`;
        alertDiv.style.cssText = 'top: 20px; right: 20px; z-index: 9999; min-width: 300px;';
        alertDiv.innerHTML = `
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;
        document.body.appendChild(alertDiv);
        
        setTimeout(() => {
            const closeBtn = alertDiv.querySelector('.btn-close');
            if (closeBtn) closeBtn.click();
        }, 5000);
    }
};

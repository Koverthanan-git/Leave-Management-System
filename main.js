// API Base URL
const API_BASE_URL = '/api';

// DOM Elements
const leaveForm = document.getElementById('leave-form');
const leaveHistoryTable = document.getElementById('leave-history');
const leaveBalanceCards = document.querySelectorAll('.leave-balance-card');
const upcomingLeavesList = document.getElementById('upcoming-leaves');

// Auth functions
async function checkAuth() {
    try {
        const token = getCookie('access_token');
        if (!token) {
            window.location.href = '/login';
            return null;
        }
        
        const response = await fetch(`${API_BASE_URL}/me`, {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });
        
        if (!response.ok) {
            window.location.href = '/login';
            return null;
        }
        
        return await response.json();
    } catch (error) {
        console.error('Auth check failed:', error);
        window.location.href = '/login';
        return null;
    }
}

// Leave functions
async function loadLeaveBalance() {
    try {
        const token = getCookie('access_token');
        const response = await fetch(`${API_BASE_URL}/leave/balance`, {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });
        
        if (!response.ok) {
            throw new Error('Failed to load leave balance');
        }
        
        const data = await response.json();
        updateLeaveBalanceUI(data.leave_balance);
    } catch (error) {
        console.error('Error loading leave balance:', error);
        showError('Failed to load leave balance');
    }
}

async function applyForLeave(leaveData) {
    try {
        const token = getCookie('access_token');
        const response = await fetch(`${API_BASE_URL}/leave/apply`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify(leaveData)
        });
        
        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Failed to apply for leave');
        }
        
        return await response.json();
    } catch (error) {
        console.error('Error applying for leave:', error);
        throw error;
    }
}

async function loadLeaveHistory() {
    try {
        const token = getCookie('access_token');
        const response = await fetch(`${API_BASE_URL}/leave/history`, {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });
        
        if (!response.ok) {
            throw new Error('Failed to load leave history');
        }
        
        const data = await response.json();
        updateLeaveHistoryUI(data.leaves);
    } catch (error) {
        console.error('Error loading leave history:', error);
        showError('Failed to load leave history');
    }
}

// UI Update functions
function updateLeaveBalanceUI(balance) {
    if (!balance) return;
    
    leaveBalanceCards.forEach(card => {
        const type = card.dataset.type;
        const valueElement = card.querySelector('.leave-value');
        if (valueElement && balance[type] !== undefined) {
            valueElement.textContent = balance[type];
        }
    });
}

function updateLeaveHistoryUI(leaves) {
    if (!leaveHistoryTable) return;
    
    const tbody = leaveHistoryTable.querySelector('tbody');
    if (!tbody) return;
    
    tbody.innerHTML = '';
    
    if (!leaves || leaves.length === 0) {
        const row = document.createElement('tr');
        row.innerHTML = `<td colspan="6" class="text-center py-4">No leave history found</td>`;
        tbody.appendChild(row);
        return;
    }
    
    leaves.forEach(leave => {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td>${formatDate(leave.start_date)} - ${formatDate(leave.end_date)}</td>
            <td>${leave.leave_type}</td>
            <td>${leave.days}</td>
            <td><span class="status-badge ${leave.status}">${leave.status}</span></td>
            <td>${leave.reason || '-'}</td>
        `;
        tbody.appendChild(row);
    });
}

// Helper functions
function getCookie(name) {
    const value = `; ${document.cookie}`;
    const parts = value.split(`; ${name}=`);
    if (parts.length === 2) return parts.pop().split(';').shift();
    return null;
}

function formatDate(dateString) {
    const options = { year: 'numeric', month: 'short', day: 'numeric' };
    return new Date(dateString).toLocaleDateString(undefined, options);
}

function showError(message) {
    // Implement error display logic
    console.error(message);
}

// Event Listeners
document.addEventListener('DOMContentLoaded', async () => {
    const user = await checkAuth();
    if (!user) return;
    
    // Load initial data
    await Promise.all([
        loadLeaveBalance(),
        loadLeaveHistory()
    ]);
    
    // Setup form submission
    if (leaveForm) {
        leaveForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            
            const formData = new FormData(leaveForm);
            const leaveData = {
                leave_type: formData.get('leave_type'),
                start_date: formData.get('start_date'),
                end_date: formData.get('end_date'),
                reason: formData.get('reason')
            };
            
            try {
                const result = await applyForLeave(leaveData);
                // Show success message
                alert('Leave application submitted successfully!');
                // Reset form
                leaveForm.reset();
                // Refresh data
                await loadLeaveBalance();
                await loadLeaveHistory();
            } catch (error) {
                showError(error.message || 'Failed to submit leave application');
            }
        });
    }
});

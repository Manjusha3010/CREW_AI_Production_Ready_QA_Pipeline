import * as dotenv from 'dotenv';

dotenv.config();

export interface TestUser {
    username: string;
    password: string;
}

export interface AppConfig {
    baseUrl: string;
    testUser: TestUser;
    defaultTimeout: number;
}

export const config: AppConfig = {
    baseUrl: process.env.BASE_URL || 'http://localhost:3000',
    testUser: {
        username: process.env.TEST_USERNAME || 'testuser@example.com',
        password: process.env.TEST_PASSWORD || 'SecurePass123',
    },
    defaultTimeout: parseInt(process.env.DEFAULT_TIMEOUT || '30000', 10),
};

export default config;

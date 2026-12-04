package co.wataboo.triade.auth;

import android.app.Activity;
import android.os.CancellationSignal;
import androidx.credentials.Credential;
import androidx.credentials.CredentialManager;
import androidx.credentials.CredentialManagerCallback;
import androidx.credentials.CustomCredential;
import androidx.credentials.GetCredentialRequest;
import androidx.credentials.GetCredentialResponse;
import androidx.credentials.exceptions.GetCredentialException;
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption;
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential;
import com.google.firebase.FirebaseApp;
import com.google.firebase.auth.FirebaseAuth;
import com.google.firebase.auth.FirebaseUser;
import com.google.firebase.auth.GoogleAuthProvider;
import com.google.firebase.auth.UserInfo;
import java.util.concurrent.Executor;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Native-only authentication adapter for the next identity profile.
 * Requires configured Firebase project and matching production signing certificate.
 * No JavascriptInterface, no Gmail scope, no password collection or token logging.
 * A successful online Firebase exchange and forced refresh precede local enrollment.
 */
public final class GoogleIdentity {
    private final AtomicBoolean active = new AtomicBoolean(false);

    public interface Callback {
        void verified(String project, String firebaseUid, String googleSub, String email);
        void failed(String reason);
    }

    public void signIn(Activity activity, String webClientId, Callback callback) {
        if (!active.compareAndSet(false, true)) {
            callback.failed("AUTH_IN_PROGRESS");
            return;
        }
        if (webClientId == null || !webClientId.matches("[0-9]+-[A-Za-z0-9_-]+\\.apps\\.googleusercontent\\.com")) {
            fail(callback, "OAUTH_CLIENT_NOT_CONFIGURED");
            return;
        }
        final FirebaseAuth auth;
        try {
            auth = FirebaseAuth.getInstance();
            // Never use a previously cached Firebase user as proof of this login.
            auth.signOut();
        } catch (RuntimeException e) {
            fail(callback, "FIREBASE_NOT_CONFIGURED");
            return;
        }
        try {
            GetSignInWithGoogleOption option = new GetSignInWithGoogleOption.Builder(webClientId).build();
            GetCredentialRequest request = new GetCredentialRequest.Builder()
                .addCredentialOption(option).build();
            Executor main = activity.getMainExecutor();
            CredentialManager.create(activity).getCredentialAsync(
                activity, request, new CancellationSignal(), main,
                new CredentialManagerCallback<GetCredentialResponse, GetCredentialException>() {
                    @Override public void onResult(GetCredentialResponse result) {
                        try {
                            if (activity.isFinishing() || activity.isDestroyed()) {
                                fail(callback, "ACTIVITY_CLOSED");
                                return;
                            }
                            Credential cred = result.getCredential();
                            if (!(cred instanceof CustomCredential)
                                || !GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL.equals(cred.getType())) {
                                fail(callback, "UNEXPECTED_CREDENTIAL");
                                return;
                            }
                            String token = GoogleIdTokenCredential.createFrom(cred.getData()).getIdToken();
                            auth.signInWithCredential(GoogleAuthProvider.getCredential(token, null))
                                .addOnCompleteListener(main, login -> {
                                    if (!login.isSuccessful() || login.getResult() == null
                                        || login.getResult().getUser() == null) {
                                        auth.signOut();
                                        fail(callback, "GOOGLE_SERVER_VALIDATION_FAILED");
                                        return;
                                    }
                                    FirebaseUser user = login.getResult().getUser();
                                    user.reload().addOnCompleteListener(main, reload -> {
                                        if (!reload.isSuccessful()) {
                                            auth.signOut();
                                            fail(callback, "IDENTITY_RELOAD_FAILED");
                                            return;
                                        }
                                        user.getIdToken(true).addOnCompleteListener(main, refreshed -> {
                                            try {
                                                if (!refreshed.isSuccessful() || refreshed.getResult() == null
                                                    || refreshed.getResult().getToken() == null
                                                    || !user.isEmailVerified()
                                                    || !"google.com".equals(refreshed.getResult().getSignInProvider())) {
                                                    fail(callback, "IDENTITY_NOT_VERIFIED");
                                                    return;
                                                }
                                                String sub = null;
                                                for (UserInfo p : user.getProviderData()) {
                                                    if ("google.com".equals(p.getProviderId())) {
                                                        sub = p.getUid();
                                                        break;
                                                    }
                                                }
                                                String project = FirebaseApp.getInstance().getOptions().getProjectId();
                                                String email = user.getEmail();
                                                if (project == null || sub == null || sub.isEmpty()
                                                    || email == null || activity.isFinishing() || activity.isDestroyed()) {
                                                    fail(callback, "IDENTITY_INCOMPLETE");
                                                    return;
                                                }
                                                active.set(false);
                                                callback.verified(project, user.getUid(), sub, email);
                                            } finally {
                                                // Local access is governed by its own enrolled credential.
                                                // No remote refresh token is needed for offline chat.
                                                auth.signOut();
                                            }
                                        });
                                    });
                                });
                        } catch (RuntimeException e) {
                            auth.signOut();
                            fail(callback, "CREDENTIAL_REJECTED");
                        }
                    }
                    @Override public void onError(GetCredentialException error) {
                        auth.signOut();
                        fail(callback, "GOOGLE_SIGN_IN_CANCELLED_OR_UNAVAILABLE");
                    }
                });
        } catch (RuntimeException e) {
            auth.signOut();
            fail(callback, "CREDENTIAL_MANAGER_UNAVAILABLE");
        }
    }

    private void fail(Callback callback, String reason) {
        active.set(false);
        callback.failed(reason);
    }
}

// CHECK_FAST only: production headers, no renderer/Android/native-library packaging.
#include "SolumProjectManifest.h"
#include <iostream>
#include <iterator>

int main() {
    const std::string input((std::istreambuf_iterator<char>(std::cin)), {});
    try {
        std::cout << solum::creator::ProjectManifest::decode(input).encode() << '\n';
        return 0;
    } catch (const solum::creator::ContractError& error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
